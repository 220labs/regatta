#!/usr/bin/env bash
# crew-report's suite: synthetic transcripts under a scratch HOME and config dir, every name made
# up. The design's fixtures 1 (only typed prompts count; launchers dropped), 2 (one session in two
# login dirs and the archive counts once), 3 (two notes, one save minute, two audio files: both
# count), 4 (a scratch repo: docs added under the default excludes and with none), 5 (no config, no
# usage-report: prompts-only rows and the "not found" line), 6 (a gap across Sunday midnight splits
# into two weeks) and 7 (an HTML doc with Chrome missing: read statically); plus a recording that
# overlaps a prompt run (counted once), the size fallback and the unresolved count; then, for
# measured reading, 8 (heartbeats join at 5 min: two runs, 5 min), 9 (two tabs, two docs: one
# minute), 10 (another viewer: never charged), 11 (a repo outside projects_root: a "?" row), 12
# (reading inside a prompt run: 25 min, not 30), and the drain's lines.
#   bash modules/plumb/tests/crew-report.sh
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
set -u
D="$(cd "$(dirname "$0")/.." && pwd)"
T="$(mktemp -d)"
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
trap 'rm -rf "$T"' EXIT
# a recursive delete under HOME goes through the suite library's rm_own: only under this suite's own $T
# (the core's check, home_rm); its has/check give way to this suite's own, defined below
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
export HOME="$T/home" REGATTA_CONFIG="$T/config" TZ=UTC ACCOUNTS_FILE="$T/accounts.json"
unset CLAUDE_CONFIG_DIR CREW_REPORT_CONFIG REGATTA_LEGACY REGATTA_HOME
# `week` asks keel to drain first: never in a test unless the case is about the drain. Peer tools
# are pinned per case (a stub, or "none"), never found: a module moving into the checkout would
# otherwise swap a stub for the real tool.
export CREW_REPORT_NO_DRAIN=1 CREW_REPORT_KEEL=none CREW_REPORT_PUBLISH=none CREW_REPORT_USAGE_REPORT=none
mkdir -p "$HOME/.claude/projects/-alpha" "$HOME/.claude-b/projects/-alpha" "$HOME/projects/alpha/.git" \
         "$HOME/projects/alpha/docs" "$HOME/projects/beta/.git" "$HOME/projects/transcripts/alpha" "$(cfg_own)"
printf '{"accounts": [{"label": "one", "provider": "claude", "home": "~/.claude", "primary": true},
 {"label": "two", "provider": "claude", "home": "~/.claude-b"}]}\n' > "$ACCOUNTS_FILE"

python3 - "$HOME" <<'PY'
import json, sys
home = sys.argv[1]
A, B = home + "/projects/alpha", home + "/projects/beta"
n = [0]
def ev(sid, ts, cwd, content, origin="human", entry="claude-vscode", **kw):
    n[0] += 1
    d = {"type": "user", "uuid": "u%03d" % n[0], "sessionId": sid, "timestamp": ts, "cwd": cwd,
         "entrypoint": entry, "message": {"role": "user", "content": content}}
    if origin:
        d["origin"] = {"kind": origin}
    d.update(kw)
    return d
def write(path, rows):
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
s1 = [
    ev("s1", "2026-03-02T10:00:00Z", A, "hello there"),
    ev("s1", "2026-03-02T10:01:00Z", A, [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}], origin=None),
    ev("s1", "2026-03-02T10:02:00Z", A, [{"type": "text", "text": "skill body"}], origin=None, isMeta=True),
    ev("s1", "2026-03-02T10:03:00Z", A, "<task-notification>done</task-notification>", origin="task-notification"),
    ev("s1", "2026-03-02T10:04:00Z", A, "a hand-back", origin="peer", isMeta=True),
    ev("s1", "2026-03-02T10:05:00Z", A + "/docs", "<command-message>name</command-message>\n<command-name>/name</command-name>"),
    {"type": "attachment", "uuid": "q1", "sessionId": "s1", "timestamp": "2026-03-02T10:06:00Z", "cwd": A,
     "attachment": {"type": "queued_command", "prompt": "hello there", "origin": {"kind": "human"}}},
    ev("s1", "2026-03-02T10:07:00Z", A, "a relayed message", origin=None, promptSource="sdk"),
    ev("s1", "2026-03-02T10:08:00Z", A, "<command-name>/model</command-name>\n<command-args></command-args>", origin=None),
]
s2 = [
    ev("s2", "2026-03-02T11:00:00Z", A, "You are an unattended session started by dispatch for a branch", entry="cli"),
    ev("s2", "2026-03-02T11:05:00Z", A, "carry on", entry="cli"),
]
s3 = [
    ev("s3", "2026-03-02T12:00:00Z", A, "<command-message>pickup</command-message>\n<command-name>/pickup</command-name>\n<command-args>'claude/x' --fresh</command-args>"),
    ev("s3", "2026-03-02T12:03:00Z", A, "go"),
]
s4 = [
    ev("s4", "2026-03-08T23:50:00Z", B, "late on a Sunday"),
    ev("s4", "2026-03-09T00:10:00Z", B, "early on a Monday"),
]
write(home + "/.claude/projects/-alpha/s1.jsonl", s1)
write(home + "/.claude/projects/-alpha/s2.jsonl", s2)
write(home + "/.claude/projects/-alpha/s3.jsonl", s3)
write(home + "/.claude/projects/-alpha/s4.jsonl", s4)
PY

rc=0
ok() { echo "ok   $1"; }
bad() { echo "FAIL $1"; echo "$2" | sed 's/^/     /'; rc=1; }
has() { broke --first has "$@" && { rc=1; return; }; case "$2" in *"$3"*) ok "$1" ;; *) bad "$1" "$2" ;; esac; }
lacks() { broke --first lacks "$@" && { rc=1; return; }; case "$2" in *"$3"*) bad "$1" "$2" ;; *) ok "$1" ;; esac; }
run() { python3 "$D/bin/crew-report" week "$@" 2>&1; }

out=$(run --week 2026-W10)
has "1: typed prompts only — hello, /name, /model, the line after a pickup prefill" "$out" "| alpha | 4 · 8 min |"
has "1: a subfolder's session is its repo's" "$out" "| alpha |"
case "$out" in *"alpha/docs"*) bad "1: no row for a subfolder" "$out" ;; *) ok "1: no row for a subfolder" ;; esac
has "1: the dispatch session and the pickup prefill are machine starts" "$out" "machine starts 3"
has "1: the relay is not counted" "$out" "relays 1"

cp "$HOME/.claude/projects/-alpha/s1.jsonl" "$HOME/.claude-b/projects/-alpha/s1.jsonl"
cp "$HOME/.claude/projects/-alpha/s1.jsonl" "$HOME/projects/transcripts/alpha/2026-03-02-s1.jsonl"
out=$(run --week 2026-W10)
has "2: two copies of one session count once" "$out" "| alpha | 4 · 8 min |"

has "5: no config — defaults, said" "$out" "No config at"
has "5: no usage-report — the not-found line" "$out" "Cost: usage-report not found."

has "6: Sunday's side of a midnight gap" "$out" "| beta | 1 · 10 min |"
out=$(run --week 2026-W11)
has "6: Monday's side, in the next week" "$out" "| beta | 1 · 10 min |"

out=$(run --week 2026-W10 --until 2026-03-02T10:06:00)
has "--until cuts the replay: a prompt after it never existed" "$out" "| alpha | 2 · 5 min |"

mkdir -p "$(cfg_own plumb)"
printf '{"machine_prompts": ["^hello there$"], "reports": "%s/reports"}\n' "$T" > "$(cfg_own plumb/crew-report.json)"
out=$(run --week 2026-W10 --write)
has "config: a deployment's own launcher pattern drops its prompt" "$(cat "$T/reports/2026-W10.md")" "| alpha | 3 · 3 min |"
[ ! -e "$T/reports/latest.md" ] && ok "--write: a backfill of an old week leaves latest.md alone" || bad "--write: a backfill wrote latest.md" "$out"
out=$(run --write)
lw=$(python3 -c 'import datetime as d; y, w, _ = (d.datetime.now(d.timezone.utc) - d.timedelta(days=7)).isocalendar(); print(f"{y}-W{w:02d}")')
[ -f "$T/reports/latest.md" ] && [ -f "$T/reports/$lw.md" ] && ok "--write: the last complete week writes latest.md beside it" || bad "--write: latest.md for the last complete week" "$out"
out=$(run --week 2026-W10 --until 2026-03-02T10:06:00 --write)
has "--write: a replay's cut never writes" "$out" "--until is a replay"

# ---- recordings: notes with front matter, audio files under a mapped root, a stub for afinfo ----
mkdir -p "$T/notes/sub" "$T/audio"
for f in one.m4a two.ogg long-sail.m4a; do : > "$T/audio/$f"; done   # .ogg: a voice note from Telegram
# The stub answers like afinfo: 60 s, or 300 s for a file named long.
cat > "$T/afinfo" <<'STUB'
#!/bin/sh
case "$1" in *long*) echo "estimated duration: 300.00 sec" ;; *) echo "estimated duration: 60.00 sec" ;; esac
STUB
chmod +x "$T/afinfo"
note() {  # file recorded audio body [size]
  printf -- '---\nsource: voice\nrecorded: %s\naudio: %s\n%sMade-up title\n---\n%s\n' "$2" "$3" "${5:+size: $5
}" "$4" > "$T/notes/$1"
}
note n1.md "2026-03-04 09:30" /aud/one.m4a "A gizmo plan."
note sub/n2.md "2026-03-04 09:30" /aud/two.ogg "The GIZMO again."
note n3.md "2026-03-04 09:30" /aud/one.m4a "A second note of the same gizmo recording."
note n4.md "2026-03-04 09:31" /aud/other.m4a "Nothing about the topic."
note n5.md "2026-03-02 10:10" /aud/long-sail.m4a "A sailing trip."
note n6.md "2026-03-05 08:00" /aud/gone-one.m4a "Zephyr notes, file gone."
note n7.md "2026-03-05 09:00" /aud/gone-two.m4a "More zephyr notes, file gone, size known." "0.48 MB"
cat > "$T/rec.json" <<EOF
{"machine_prompts": ["^hello there\$"], "notes": "$T/notes", "audio_roots": {"/aud": "$T/audio"},
 "projects": {"delta": {"terms": ["gizm[o]"]}, "alpha": {"terms": ["sail(ing)?"]}, "eps": {"terms": ["zephyr"]}}}
EOF
runc() { CREW_REPORT_CONFIG="$1" CREW_REPORT_AFINFO="$T/afinfo" python3 "$D/bin/crew-report" week "${@:2}" 2>&1; }
out=$(runc "$T/rec.json" --week 2026-W10)
has "3: two notes, one save minute, two files: both count (2 min, 2 files)" "$out" "| delta | 0 · 0 min | — | 2 · 2 min | — | 2 min |"
has "3: the same file in two notes counts once; a note off the terms none" "$out" "delta 2 files"
has "rec: a recording inside a prompt run is counted once (prompts 3, recording 5 over 10:05-10:10, union 5)" "$out" "| alpha | 3 · 3 min | — | 1 · 5 min | — | 5 min |"
has "rec: no stub answer and no size is 0 min, said" "$out" "1 file unresolved"
has "rec: no stub answer, size 0.48 MB (the notes' own format) at 64 kbit/s is 60 s, said" "$out" "eps 2 files, 1 est. from size"
has "rec: the row holds the size estimate" "$out" "| eps | 0 · 0 min | — | 2 · 1 min | — | 1 min |"
case "$out" in *gizm*|*zephyr*|*sail*|*one.m4a*|*Made-up*|*n1.md*) bad "rec: no title, term or file name in the report" "$out" ;; *) ok "rec: no title, term or file name in the report" ;; esac
out=$(runc "$T/rec.json" --week 2026-W10 --until 2026-03-04T09:00)
case "$out" in *"delta "*) bad "rec: a replay cut before the save leaves the recordings out" "$out" ;; *) ok "rec: a replay cut before the save leaves the recordings out" ;; esac
printf '{"notes": "%s/none"}\n' "$T" > "$T/norec.json"
out=$(runc "$T/norec.json" --week 2026-W10)
has "rec: a notes folder that is not there is said, not fatal" "$out" "Recordings: the \`notes\` folder is not found"

# Which notes are recordings, and whose: a written note is none (by its `audio:` file, or its source
# with no size), and `notes_by` leaves out a note whose `by:` names someone else.
mkdir -p "$T/kinds" "$T/whose"
for f in v1 v2 v3 v4; do : > "$T/audio/$f.M4A"; done
kind() {  # folder file minute audio [front matter line]...
  local d="$T/$1" f="$2" m="$3" a="$4"; shift 4
  { printf -- '---\nrecorded: 2026-03-04 %s\naudio: %s\n' "$m" "$a"; [ $# = 0 ] || printf '%s\n' "$@"; printf -- '---\nquokka\n'; } > "$d/$f.md"
}
kinds() {  # folder [notes_by]
  printf '{"notes": "%s/%s", "audio_roots": {"/aud": "%s/audio"}, "notes_by": %s, "projects": {"delta": {"terms": ["quokka"]}}}\n' \
    "$T" "$1" "$T" "${2:-[]}" > "$T/kinds.json"
  runc "$T/kinds.json" --week 2026-W10
}
kind kinds k1 09:00 /aud/v1.M4A "source: voice memo"
kind kinds k2 09:10 /aud/words.txt "source: written note"
kind kinds k3 09:20 /aud/words.md "source: voice memo" "size: 4.0 MB"
kind kinds k4 09:30 /aud/v2.M4A "source: written note"
kind kinds k5 09:40 /aud/v3.M4A "source: written note" "size: 1.0 MB"
out=$(kinds kinds)
has "kinds: written notes and a .txt or .md \`audio:\` are no recordings; a sized audio file under that source is one" "$out" "| delta | 0 · 0 min | — | 2 · 2 min | — | 2 min |"
kind whose b1 09:00 /aud/v1.M4A "by: owner"
kind whose b2 09:10 /aud/v2.M4A "by: guest"
kind whose b3 09:20 /aud/v3.M4A
kind whose b4 09:30 /aud/v4.M4A "by: both"
out=$(kinds whose)
has "by: no \`notes_by\` counts everyone's" "$out" "| delta | 0 · 0 min | — | 4 · 4 min | — | 4 min |"
out=$(kinds whose '["Owner"]')
has "by: \`notes_by\` counts its names and a note with no \`by:\`, case-blind" "$out" "| delta | 0 · 0 min | — | 2 · 2 min | — | 2 min |"
out=$(kinds whose '["owner", "both"]')
has "by: every listed value counts" "$out" "| delta | 0 · 0 min | — | 3 · 3 min | — | 3 min |"
has "by: a bare string is refused, never matched by its substrings" "$(kinds whose '"owner"')" "notes_by is not a list"

# The line says how many notes `notes_by` left out: the week's matching ones alone, so not another
# week's note, one off the terms, or one a replay's cut comes before.
kind whose b5 09:40 /aud/v1.M4A "by: guest"
printf -- '---\nrecorded: 2026-03-20 09:00\naudio: /aud/v1.M4A\nby: guest\n---\nquokka\n' > "$T/whose/b6.md"
printf -- '---\nrecorded: 2026-03-04 09:45\naudio: /aud/v1.M4A\nby: guest\n---\nelsewise\n' > "$T/whose/b7.md"
out=$(kinds whose '["owner"]')
has "left: the week's matching notes \`notes_by\` left out are counted on the line" "$out" "overlap counted once. 3 notes left out by \`notes_by\`."
has "left: a note with no \`by:\` still counts when every named one is left out" "$(kinds whose '["nobody"]')" "1 file. Total = prompts, replies, recordings and reading as one union, overlap counted once. 4 notes left out"
printf '{"notes": "%s/whose", "audio_roots": {"/aud": "%s/audio"}, "notes_by": ["owner"], "projects": {"delta": {"terms": ["quokka"]}}}\n' "$T" "$T" > "$T/left.json"
case "$(runc "$T/left.json" --week 2026-W10 --until 2026-03-04T09:05)" in
  *"left out by"*) bad "left: a replay's cut counts no note saved after it" "" ;; *) ok "left: a replay's cut counts no note saved after it" ;; esac
CREW_REPORT_CONFIG="$T/left.json" CREW_REPORT_AFINFO="$T/afinfo" python3 - "$D/bin/crew-report" <<'PYL' && ok "left: a scope's node report counts its own projects' notes; all left out is said" || bad "left: node count or empty line" "see the python error above"
import importlib.machinery as m, importlib.util as u, sys
l = m.SourceFileLoader("cr", sys.argv[1]); s = u.spec_from_loader("cr", l); cr = u.module_from_spec(s); l.exec_module(cr)
c = cr.load_config()
d = cr.week_data(c, "2026-W10")
d["scopes"] = {"delta": frozenset(["qz"])}
line = lambda **kw: next(x for x in cr.render(c, "2026-W10", d, **kw).splitlines() if x.startswith("Recordings"))
assert "3 notes left out by `notes_by`" in line(scope="qz"), line(scope="qz")
assert "left out" not in line(scope="qz-other"), line(scope="qz-other")
d["rec"] = {}
assert line() == "Recordings: none in the week; 3 notes left out by `notes_by`.", line()
PYL

# A folder this process may not look into (launchd's python3 lacks some grants): the size estimate
# counts, and an unreadable `notes` folder is said; neither ends the report. The refusal is patched
# in, since a chmod refuses nothing to a suite run as root.
mkdir -p "$T/audio/locked" && : > "$T/audio/locked/v.m4a"
kind kinds k6 09:50 /aud/locked/v.m4a "size: 0.48 MB"
CREW_REPORT_AFINFO="$T/afinfo" python3 - "$D/bin/crew-report" "$T" <<'PYP' && ok "perm: a refused audio file counts by size; a refused \`notes\` folder, folder under it or note is said" || bad "perm: PermissionError" "see the python error above"
import datetime as dt, importlib.machinery as m, importlib.util as u, sys
from pathlib import Path
from unittest import mock
l = m.SourceFileLoader("cr", sys.argv[1]); s = u.spec_from_loader("cr", l); cr = u.module_from_spec(s); l.exec_module(cr)
T = sys.argv[2]
def refusing(name, part):
    real = getattr(Path, name)
    def f(self, *a, **kw):
        if part in str(self):
            raise PermissionError(1, "Operation not permitted", str(self))
        return real(self, *a, **kw)
    return mock.patch.object(Path, name, f)
c = {"notes": T + "/kinds", "notes_by": [], "audio_roots": {"/aud": T + "/audio"}, "projects": {"delta": {"terms": ["quokka"]}}}
start, stop = dt.datetime(2026, 3, 2, tzinfo=dt.timezone.utc), dt.datetime(2026, 3, 9, tzinfo=dt.timezone.utc)
with refusing("is_file", "/locked/"):
    assert cr.audio_seconds(Path(T + "/audio/locked/v.m4a")) is None
    out, why = cr.recordings(c, start, stop, dt.timezone.utc)
assert (out["delta"]["files"], out["delta"]["est"], why) == (3, 1, ""), (out, why)
with refusing("is_dir", "/kinds"):
    out, why = cr.recordings(c, start, stop, dt.timezone.utc)
assert out == {} and why == "the `notes` folder is unreadable: recordings skipped", (out, why)
with refusing("read_text", "/kinds/k1.md"):
    out, why = cr.recordings(c, start, stop, dt.timezone.utc)
assert out["delta"]["files"] == 2 and why == "1 note under `notes` unreadable", (out, why)
real_walk = cr.os.walk
def walk(top, onerror=None):
    onerror(PermissionError(1, "Operation not permitted"))
    return real_walk(top, onerror=onerror)
with refusing("read_text", "/kinds/k1.md"), mock.patch.object(cr.os, "walk", walk):
    out, why = cr.recordings(c, start, stop, dt.timezone.utc)
assert why == "1 folder and 1 note under `notes` unreadable", why
PYP

# ---- estimated reading: a scratch repo, docs added by author date, content at the newest ref ----
G="$HOME/projects/gamma"
mkdir -p "$G/docs" "$G/research/sources"
words() { i=0; while [ "$i" -lt "$1" ]; do printf 'word '; i=$((i + 1)); done; printf '\n'; }
g() { git -C "$G" -c commit.gpgsign=false -c user.name=t -c user.email=crew-test "$@"; }
git -C "$G" init -q -b main
words 10 > "$G/docs/a.md"                      # the add-commit holds an early draft
words 200 > "$G/research/sources/b.md"
words 200 > "$G/TODO.md"
printf '<html><head><title>Made up</title><style>p{}</style></head><body><p>one two three four</p>
<script>var x = "not text";</script><table><tr><td>a b c d</td></tr></table></body></html>\n' > "$G/docs/page.html"
g add -A
GIT_AUTHOR_DATE=2026-03-03T12:00:00+00:00 GIT_COMMITTER_DATE=2026-03-03T12:00:00+00:00 g commit -q -m "add"
# A doc whose author date is the Sunday before the week, committed (rebased) inside it.
words 300 > "$G/docs/rebased.md"
g add -A
GIT_AUTHOR_DATE=2026-03-01T12:00:00+00:00 GIT_COMMITTER_DATE=2026-03-03T13:00:00+00:00 g commit -q -m "rebased"
# The finished text sits on a branch main never saw: 696 prose words and a 4-word link line, a
# 300-word fenced block and a 300-word table row = 700 + 150 + 150 = 1000 words = 5 min.
g checkout -q -b feat
{ words 696
  printf 'see [two words](http://example.invalid/a/very/long/url) <b>now</b> https://example.invalid/bare\n'
  printf '```\n'; words 300; printf '```\n| '; words 300 | tr -d '\n'; printf ' |\n|---|\n'; } > "$G/docs/a.md"
g add -A
GIT_AUTHOR_DATE=2026-03-04T12:00:00+00:00 GIT_COMMITTER_DATE=2026-03-04T12:00:00+00:00 g commit -q -m "finish"
g checkout -q main
cat > "$T/read.json" <<EOF
{"chrome": "$T/no-such-chrome", "projects": {"gamma": {}}}
EOF
out=$(runc "$T/read.json" --week 2026-W10)
has "4: default excludes — one doc plus the page; TODO.md and the sources dir out" "$out" "- gamma — docs added: 2; html: 0 rendered, 1 static"
has "4: the newest ref's text (not the draft), links and fences weighed: 1000 + 6 words = 5 min" "$out" "| gamma | 0 · 0 min | — | — | — | 0 min | 0 min / 0 min | 5 min |"
has "4: reading is reference only — the total stays the prompts' (10 + 8) and the column holds 5" "$out" "**18 min** | 8 min / 18 min | 5 min |"
python3 - "$D/bin/crew-report" "$G" <<'PY' && ok "4: word weights exact — 1000 words of the finished text, 6 of the page" || bad "4: word weights exact" "see the python error above"
import importlib.machinery as m, importlib.util as u, subprocess, sys
l = m.SourceFileLoader("cr", sys.argv[1]); s = u.spec_from_loader("cr", l); cr = u.module_from_spec(s); l.exec_module(cr)
md = subprocess.run(["git", "-C", sys.argv[2], "show", "feat:docs/a.md"], capture_output=True, text=True).stdout
assert cr.md_words(md) == 1000.0, cr.md_words(md)
html = subprocess.run(["git", "-C", sys.argv[2], "show", "main:docs/page.html"], capture_output=True, text=True).stdout
assert cr.html_words(html) == 6.0, cr.html_words(html)
PY
has "7: Chrome missing — the HTML doc is read statically, said" "$out" "html: 0 rendered, 1 static"
printf '{"exclude": [], "chrome": "%s/no-such-chrome", "projects": {"gamma": {}}}\n' "$T" > "$T/read-none.json"
out=$(runc "$T/read-none.json" --week 2026-W10)
has "4: an empty exclude — four docs, not the one rebased from the week before" "$out" "- gamma — docs added: 4"
has "4: and their words, 1406 = 7 min" "$out" "| 7 min |"
printf '{"exclude": [], "chrome": "%s/no-such-chrome", "projects": {"gamma": {"reading": {"exclude": ["b.md", "docs/page.*", "TODO.md"]}}}}\n' "$T" > "$T/read-pe.json"
out=$(runc "$T/read-pe.json" --week 2026-W10)
has "4: a project's excludes — a bare name anywhere, a path glob" "$out" "- gamma — docs added: 1"
# Records moved in from another repo (coding-scope S7): their commit's trailer says they were written elsewhere, before
words 400 > "$G/docs/moved-in.md"
g add -A
GIT_AUTHOR_DATE=2026-03-04T13:00:00+00:00 GIT_COMMITTER_DATE=2026-03-04T13:00:00+00:00 g commit -q -m $'records move in\n\nRecords-moved-from: the old repo'
out=$(runc "$T/read-none.json" --week 2026-W10)
has "4: a commit that moved records in adds no doc to the week" "$out" "- gamma — docs added: 4"
# …and with a path scope (logbook moved-trailer-scope), only the files it covers: a curated step's own new doc
# rides the import's commit and is added that week
mkdir -p "$G/docs/step"; words 1 > "$G/docs/moved-too.md"; words 1 > "$G/docs/step/own.md"
g add -A
GIT_AUTHOR_DATE=2026-03-04T14:00:00+00:00 GIT_COMMITTER_DATE=2026-03-04T14:00:00+00:00 g commit -q -m $'a step and its import\n\nRecords-moved-from: the old repo -- docs/ :!docs/step/'
out=$(runc "$T/read-none.json" --week 2026-W10)
has "4: a scoped trailer adds the step's own doc, never the imported one" "$out" "- gamma — docs added: 5"
g reset -q --hard HEAD~1   # the later cases count gamma's W10 docs without this commit
out=$(runc "$T/read.json" --week 2026-W11)
case "$out" in *"- gamma"*) bad "4: nothing added in the next week" "$out" ;; *) ok "4: nothing added in the next week" ;; esac

# ---- G5: the render cache — a doc rendered once is never rendered again ----
cat > "$T/chrome" <<'STUB'
#!/bin/sh
echo run >> "$STUB_CHROME_CALLS"
echo '<html><body><p>one two three four five six</p></body></html>'
STUB
chmod +x "$T/chrome"
export STUB_CHROME_CALLS="$T/chrome.calls"
printf '{"chrome": "%s/chrome", "cache": "%s/cache", "projects": {"gamma": {}}}\n' "$T" "$T" > "$T/cached.json"
: > "$STUB_CHROME_CALLS"
out=$(runc "$T/cached.json" --week 2026-W10)
has "G5: the first pass renders the page" "$out" "html: 1 rendered, 0 static"
[ "$(wc -l < "$STUB_CHROME_CALLS" | tr -d ' ')" = 1 ] && ok "G5: Chrome ran once" || bad "G5: Chrome ran once" "$(cat "$STUB_CHROME_CALLS")"
has "G5: rendered words are the DOM's (1000 of the finished text + 6 of Chrome's, not the page's own)" "$out" "| gamma | 0 · 0 min | — | — | — | 0 min | 0 min / 0 min | 5 min |"
out=$(runc "$T/cached.json" --week 2026-W10)
[ "$(wc -l < "$STUB_CHROME_CALLS" | tr -d ' ')" = 1 ] && ok "G5: the second pass renders nothing — the cache answers" || bad "G5: the second pass renders nothing" "$(cat "$STUB_CHROME_CALLS")"
has "G5: and still counts the page as rendered" "$out" "html: 1 rendered, 0 static"
case "$(cat "$T"/cache/render-v2.json)" in *one*|*gamma*|*page*|*docs*) bad "G5: the cache holds no text or path" "$(cat "$T"/cache/render-v2.json)" ;; *) ok "G5: the cache holds no text or path" ;; esac
printf '{"chrome": "%s/chrome", "cache": "", "projects": {"gamma": {}}}\n' "$T" > "$T/nocache.json"
out=$(runc "$T/nocache.json" --week 2026-W10)
[ "$(wc -l < "$STUB_CHROME_CALLS" | tr -d ' ')" = 2 ] && ok "G5: \"cache\": \"\" renders again" || bad "G5: cache off renders again" "$(cat "$STUB_CHROME_CALLS")"

# ---- G5: the transcript cache — the same answer, from fewer reads, and no prompt text kept ----
printf '{"cache": "%s/tcache"}\n' "$T" > "$T/tc-on.json"
printf '{"cache": ""}\n' > "$T/tc-off.json"
on1=$(runc "$T/tc-on.json" --week 2026-W10)
on2=$(runc "$T/tc-on.json" --week 2026-W10)
off=$(runc "$T/tc-off.json" --week 2026-W10)
[ "$on1" = "$off" ] && ok "G5: the transcript cache changes nothing in the report (cold)" || bad "G5: cold report differs from the uncached one" "$on1"
[ "$on2" = "$off" ] && ok "G5: the transcript cache changes nothing in the report (warm)" || bad "G5: warm report differs from the uncached one" "$on2"
tf=$(ls "$T"/tcache/transcripts-*.json 2>/dev/null | head -1)
[ -n "$tf" ] && ok "G5: the transcript cache file is written" || bad "G5: the transcript cache file is written" "$(ls "$T/tcache" 2>&1)"
case "$(cat "$tf" 2>/dev/null)" in *"hello there"*|*"late on a Sunday"*|*"a gizmo"*) bad "G5: the cache holds no prompt text" "see $tf" ;; *) ok "G5: the cache holds no prompt text" ;; esac
printf '{"type":"user","uuid":"u900","sessionId":"s4","timestamp":"2026-03-09T00:20:00Z","cwd":"%s/projects/beta","entrypoint":"claude-vscode","origin":{"kind":"human"},"message":{"role":"user","content":"a later line"}}\n' "$HOME" >> "$HOME/.claude/projects/-alpha/s4.jsonl"
out=$(runc "$T/tc-on.json" --week 2026-W11)
has "G5: a file that grew is read again (the cache keys on size and mtime)" "$out" "| beta | 2 · 20 min |"
printf '{"cache": "%s/tcache", "machine_prompts": ["^a later line$"]}\n' "$T" > "$T/tc-pat.json"
out=$(runc "$T/tc-pat.json" --week 2026-W11)
has "G5: a changed launcher pattern is not answered from the old cache" "$out" "| beta | 1 · 10 min |"
[ "$(ls "$T"/tcache/transcripts-*.json | wc -l | tr -d ' ')" = 1 ] && ok "G5: the old pattern's cache file is removed" || bad "G5: the old pattern's cache file is removed" "$(ls "$T/tcache")"

# ---- publish: lighthouse's tool through common.tool(); a stub on the legacy root ----
mkdir -p "$T/legacy/bin"
cat > "$T/legacy/bin/publish" <<'STUB'
#!/usr/bin/env python3
import os, sys
open(os.environ["STUB_PUBLISH_ARGS"], "a").write(" ".join(sys.argv[1:]) + "\n")
print("stub copied")
sys.exit(int(os.environ.get("STUB_PUBLISH_RC", "0")))
STUB
export STUB_PUBLISH_ARGS="$T/publish.args"
pub() {  # scope [env...] — the job's run of W10 (--write --publish) with the stub tool pinned
  printf '{"reports": "%s/pubrep", "publish": "%s"}\n' "$T" "$1" > "$T/pub.json"
  shift
  env CREW_REPORT_PUBLISH="$T/legacy/bin/publish" CREW_REPORT_CONFIG="$T/pub.json" "$@" python3 "$D/bin/crew-report" week --week 2026-W10 --write --publish 2>&1
}
: > "$STUB_PUBLISH_ARGS"
out=$(pub vault)
has "publish: the vault scope and the week file reach the tool, for Drive alone" "$(cat "$STUB_PUBLISH_ARGS")" "--vault --dest drive $T/pubrep/2026-W10.md"
has "publish: the tool's output lands in the job's log" "$out" "  stub copied"
: > "$STUB_PUBLISH_ARGS"
pub data > /dev/null
has "publish: the data scope" "$(cat "$STUB_PUBLISH_ARGS")" "--data --dest drive $T/pubrep/2026-W10.md"
: > "$STUB_PUBLISH_ARGS"
pub "" > /dev/null
[ ! -s "$STUB_PUBLISH_ARGS" ] && ok "publish: \"\" stays local — the tool is not called" || bad "publish: \"\" stays local" "$(cat "$STUB_PUBLISH_ARGS")"
out=$(pub nas)
has "publish: a scope that is neither vault nor data is said" "$out" "'nas' is not a scope"
[ ! -s "$STUB_PUBLISH_ARGS" ] && ok "publish: and nothing is published" || bad "publish: nothing published for a bad scope" "$(cat "$STUB_PUBLISH_ARGS")"
out=$(pub vault STUB_PUBLISH_RC=1); rc2=$?
has "publish: a failing tool is one logged line, local only" "$out" "publish FAILED (exit 1) — local only"
[ "$rc2" = 0 ] && ok "publish: and the run is not fatal" || bad "publish: a failure is never fatal" "exit $rc2"
[ -s "$T/pubrep/2026-W10.md" ] && ok "publish: the local file stands after a failure" || bad "publish: the local file stands" ""
printf '{"reports": "%s/pubrep2", "publish": "vault"}\n' "$T" > "$T/pub.json"
out=$(env CREW_REPORT_CONFIG="$T/pub.json" python3 "$D/bin/crew-report" week --week 2026-W10 --write --publish 2>&1)
has "publish: tool absent — the report file says local only" "$(cat "$T/pubrep2/2026-W10.md")" "publish: lighthouse not installed — local only"
case "$out" in *FAILED*) bad "publish: an absent tool is not a failure" "$out" ;; *) ok "publish: an absent tool is not a failure" ;; esac
: > "$STUB_PUBLISH_ARGS"
printf '{"reports": "%s/pubrep3", "publish": "vault"}\n' "$T" > "$T/pub.json"
out=$(env CREW_REPORT_PUBLISH="$T/legacy/bin/publish" CREW_REPORT_CONFIG="$T/pub.json" python3 "$D/bin/crew-report" week --week 2026-W10 --write 2>&1)
[ ! -s "$STUB_PUBLISH_ARGS" ] && ok "publish: a hand --write never publishes (one publisher per file: the job)" || bad "publish: a hand --write published" "$(cat "$STUB_PUBLISH_ARGS")"
has "publish: and says so" "$out" "not published — the weekly job publishes (--publish)"

# ---- schedule: a stub launchctl and a scratch LaunchAgents dir; the real ones are never touched ----
cat > "$T/launchctl" <<'STUB'
#!/bin/sh
echo "$*" >> "$STUB_LAUNCHCTL_LOG"
[ "$1" = print ] && [ -f "$STUB_LAUNCHCTL_LOADED" ] && exit 0
[ "$1" = print ] && exit 113
exit 0
STUB
chmod +x "$T/launchctl"
export STUB_LAUNCHCTL_LOG="$T/launchctl.log" STUB_LAUNCHCTL_LOADED="$T/loaded"
: > "$STUB_LAUNCHCTL_LOG"
inst() { PLUMB_LAUNCH_DIR="$T/la" PLUMB_LAUNCHCTL="$T/launchctl" sh "$D/install.sh" "$@" 2>&1; }
LABEL=dev.regatta.plumb.crew-report
out=$(inst --check)
has "schedule: --check says off before --schedule" "$out" "schedule:     off"
out=$(inst --schedule)
has "schedule: --schedule says what it scheduled" "$out" "scheduled $LABEL"
[ -f "$T/la/$LABEL.plist" ] && ok "schedule: the plist is under the given LaunchAgents dir" || bad "schedule: the plist is written" "$(ls "$T/la" 2>&1)"
[ ! -e "$HOME/Library/LaunchAgents" ] && ok "schedule: the real LaunchAgents dir is not touched" || bad "schedule: real LaunchAgents touched" "$(ls "$HOME/Library/LaunchAgents")"
# The plist names the main checkout's plumb when there is one (a worktree is removed at /finish).
common=$(git -C "$D" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)
JOB=$D
[ -n "$common" ] && [ "$(basename "$common")" = .git ] && [ -d "$(dirname "$common")/modules/plumb" ] && JOB="$(dirname "$common")/modules/plumb"
python3 - "$T/la/$LABEL.plist" "$JOB" <<'PY' && ok "schedule: label, ProgramArguments (the main checkout, --publish), Monday 07:30, PATH, log" || bad "schedule: plist content" "see the python error above"
import plistlib, sys
p = plistlib.load(open(sys.argv[1], "rb"))
assert p["Label"] == "dev.regatta.plumb.crew-report", p["Label"]
a = p["ProgramArguments"]
assert a[1:] == [sys.argv[2] + "/bin/crew-report", "week", "--write", "--publish"], a
assert p["StartCalendarInterval"] == {"Weekday": 1, "Hour": 7, "Minute": 30}, p["StartCalendarInterval"]
path = p["EnvironmentVariables"]["PATH"].split(":")
for d in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"):
    assert d in path, path
assert p["StandardOutPath"].endswith("/crew-report.log"), p["StandardOutPath"]
PY
has "schedule: the plist is bootstrapped into the user's launchd domain" "$(cat "$STUB_LAUNCHCTL_LOG")" "bootstrap gui/$(id -u) $T/la/$LABEL.plist"
out=$(inst --check)
has "schedule: --check sees a plist that is not loaded" "$out" "plist written but not loaded"
touch "$STUB_LAUNCHCTL_LOADED"
out=$(inst --check)
has "schedule: --check says loaded" "$out" "schedule:     loaded ($LABEL, Mondays 07:30)"
has "schedule: --check names the publish tool state" "$out" "publish:"
out=$(inst --remove)
has "schedule: --remove says so" "$out" "removed $LABEL"
[ ! -e "$T/la/$LABEL.plist" ] && ok "schedule: --remove deletes the plist" || bad "schedule: --remove deletes the plist" "$(ls "$T/la")"
has "schedule: and unloads it" "$(cat "$STUB_LAUNCHCTL_LOG")" "bootout gui/$(id -u)/$LABEL"

# ---- the usage job off a Mac (a yard node; trim-node-usage): usage-report's tick and its export, every 15 min ----
mkdir -p "$T/ucfg/wharf-runs" && printf 'org.example.claude\n' > "$T/ucfg/wharf-runs/label-prefix"
uinst() { REGATTA_CONFIG="$T/ucfg" PLUMB_OS="${UOS:-Linux}" PLUMB_LOG_DIR="$T/ulogs" PLUMB_LAUNCH_DIR="$T/la" PLUMB_LAUNCHCTL="$T/launchctl" sh "$D/install.sh" "$@" 2>&1; }
: > "$STUB_LAUNCHCTL_LOG"
out=$(UOS=Darwin uinst --schedule-usage --export); urc=$?
[ "$urc" = 1 ] && [ ! -e "$T/la/org.example.claude.usage.plist" ] && ok "usage job: on a Mac it refuses (the overlay writes it) and writes nothing" || bad "usage job: Darwin refuses" "$urc $out"
out=$(uinst --schedule-usage --export)
has "usage job: says what it scheduled, under the label prefix" "$out" "scheduled org.example.claude.usage (usage-report tick --export every 15 min)"
python3 - "$T/la/org.example.claude.usage.plist" "$JOB" <<'PY' && ok "usage job: label, tick --export from the main checkout, every 15 min and at load, its log" || bad "usage job: plist content" "see the python error above"
import plistlib, sys
p = plistlib.load(open(sys.argv[1], "rb"))
assert p["Label"] == "org.example.claude.usage", p["Label"]
assert p["ProgramArguments"][1:] == [sys.argv[2] + "/bin/usage-report", "tick", "--export"], p["ProgramArguments"]
assert p["StartInterval"] == 900 and p["RunAtLoad"] is True, p
assert p["Nice"] == 15 and p["LowPriorityIO"] is True, p
assert p["StandardOutPath"].endswith("/ulogs/usage.log"), p["StandardOutPath"]
PY
has "usage job: bootstrapped through the given launchctl" "$(cat "$STUB_LAUNCHCTL_LOG")" "bootstrap gui/$(id -u) $T/la/org.example.claude.usage.plist"
# a moved prefix (label-prefix-previous) and the default's label: each booted out and its plist removed beside the new load
printf 'org.old.claude\n' > "$T/ucfg/wharf-runs/label-prefix-previous"; : > "$T/la/org.old.claude.usage.plist"; : > "$T/la/dev.regatta.usage.plist"
: > "$STUB_LAUNCHCTL_LOG"; out=$(uinst --schedule-usage --export)
has "usage job: a moved prefix's job booted out" "$(cat "$STUB_LAUNCHCTL_LOG")" "bootout gui/$(id -u)/org.old.claude.usage"
has "usage job: the default label's booted out too" "$(cat "$STUB_LAUNCHCTL_LOG")" "bootout gui/$(id -u)/dev.regatta.usage"
[ ! -e "$T/la/org.old.claude.usage.plist" ] && [ ! -e "$T/la/dev.regatta.usage.plist" ] && [ -e "$T/la/org.example.claude.usage.plist" ] \
  && ok "usage job: the old plists removed, the new one kept" || bad "usage job: old plists" "$(ls "$T/la")"
rm -f "$T/ucfg/wharf-runs/label-prefix-previous"
# a label file that is there but does not read (a folder; mode 000 where this user cannot read it): the usage verbs
# refuse, never falling back to the default label beside the prefix's job (D4-A); crew-report's own verbs carry on
mv "$T/ucfg/wharf-runs/label-prefix" "$T/label-prefix.keep"; mkdir "$T/ucfg/wharf-runs/label-prefix"
for v in --schedule-usage --remove-usage; do
  : > "$STUB_LAUNCHCTL_LOG"; out=$(uinst "$v"); urc=$?
  [ "$urc" = 1 ] && [ ! -s "$STUB_LAUNCHCTL_LOG" ] && [ ! -e "$T/la/dev.regatta.usage.plist" ] && [ -e "$T/la/org.example.claude.usage.plist" ] \
    && ok "usage job: an unreadable label-prefix: $v refuses and touches no job" || bad "usage job: unreadable label-prefix, $v" "$urc $out"
done
has "usage job: …and says which file" "$out" "label-prefix does not read"
out=$(uinst --check); [ $? = 0 ] && ok "usage job: …while --check carries on" || bad "usage job: --check with an unreadable label-prefix" "$out"
rmdir "$T/ucfg/wharf-runs/label-prefix"; ln -s "$T/no-such-prefix" "$T/ucfg/wharf-runs/label-prefix"
: > "$STUB_LAUNCHCTL_LOG"; out=$(uinst --schedule-usage); urc=$?
[ "$urc" = 1 ] && [ ! -s "$STUB_LAUNCHCTL_LOG" ] && ok "usage job: a label-prefix link to nothing refuses too" || bad "usage job: dangling label-prefix" "$urc $out"
rm -f "$T/ucfg/wharf-runs/label-prefix"; printf 'org.example.claude\n' > "$T/ucfg/wharf-runs/label-prefix-previous"
chmod 000 "$T/ucfg/wharf-runs/label-prefix-previous"
if [ -r "$T/ucfg/wharf-runs/label-prefix-previous" ]; then echo "  skip an unreadable label-prefix-previous (this user reads every file)"
else
  : > "$STUB_LAUNCHCTL_LOG"; out=$(uinst --schedule-usage); urc=$?
  [ "$urc" = 1 ] && [ ! -s "$STUB_LAUNCHCTL_LOG" ] && ok "usage job: an unreadable label-prefix-previous refuses too" || bad "usage job: unreadable previous" "$urc $out"
fi
chmod 644 "$T/ucfg/wharf-runs/label-prefix-previous"; rm -f "$T/ucfg/wharf-runs/label-prefix-previous"
mv "$T/label-prefix.keep" "$T/ucfg/wharf-runs/label-prefix"
out=$(uinst --schedule-usage --bogus); [ $? = 2 ] && ok "usage job: an unknown flag is a usage error" || bad "usage job: --bogus" "$out"
out=$(UOS=Darwin uinst --remove-usage); urc=$?
[ "$urc" = 1 ] && [ -e "$T/la/org.example.claude.usage.plist" ] && ok "usage job: on a Mac --remove-usage refuses too (the overlay's job has the label)" || bad "usage job: Darwin --remove-usage" "$urc $out"
: > "$STUB_LAUNCHCTL_LOG"
out=$(uinst --remove-usage)
[ ! -e "$T/la/org.example.claude.usage.plist" ] && has "usage job: --remove-usage unloads and deletes it" "$(cat "$STUB_LAUNCHCTL_LOG")" "bootout gui/$(id -u)/org.example.claude.usage" \
  || bad "usage job: --remove-usage deletes the plist" "$(ls "$T/la")"
# a moved prefix's job still loaded (--schedule-usage never re-run since the move): --remove-usage boots it out too
printf 'org.old.claude\n' > "$T/ucfg/wharf-runs/label-prefix-previous"; : > "$T/la/org.old.claude.usage.plist"
: > "$STUB_LAUNCHCTL_LOG"; out=$(uinst --remove-usage)
[ ! -e "$T/la/org.old.claude.usage.plist" ] && has "usage job: --remove-usage boots out a moved prefix's job too" "$(cat "$STUB_LAUNCHCTL_LOG")" "bootout gui/$(id -u)/org.old.claude.usage" \
  || bad "usage job: --remove-usage leaves the old prefix's job" "$(ls "$T/la") $(cat "$STUB_LAUNCHCTL_LOG")"
rm -f "$T/ucfg/wharf-runs/label-prefix-previous"

# step-report's captures (queue-root-cause S21), on a Mac and off one
CLABEL=dev.regatta.plumb.step-capture
for o in Darwin Linux user; do   # user: a Mac's builder login, which has no gui domain
  dom=gui; [ "$o" != user ] || { dom=user; mkdir -p "$T/ucfg/wharf-runs"; echo user > "$T/ucfg/wharf-runs/launchd-domain"; }
  : > "$STUB_LAUNCHCTL_LOG"; out=$(UOS=${o/user/Darwin} uinst --schedule-captures); urc=$?
  [ $urc = 0 ] && grep -q "bootstrap $dom/$(id -u) $T/la/$CLABEL.plist" "$STUB_LAUNCHCTL_LOG" && ok "captures job: loaded ($o)" || bad "captures job: loaded ($o)" "$out"
  python3 - "$T/la/$CLABEL.plist" "$JOB" "$T/ucfg" "$dom" <<'PY' && ok "captures job: the main checkout's step-report capture, twice a week and at load ($o)" || bad "captures job: plist ($o)" "see the python error above"
import plistlib, sys
p = plistlib.load(open(sys.argv[1], "rb"))
assert p["ProgramArguments"] == ["/usr/bin/python3", sys.argv[2] + "/bin/step-report", "capture"], p["ProgramArguments"]
assert p["StartCalendarInterval"] == [{"Weekday": d, "Hour": 5, "Minute": 20} for d in (1, 4)] and p["RunAtLoad"] is True, p
assert p["EnvironmentVariables"]["REGATTA_CONFIG"] == sys.argv[3], p["EnvironmentVariables"]
assert (p.get("LimitLoadToSessionType") == "Background") == (sys.argv[4] == "user"), p
PY
  out=$(UOS=${o/user/Darwin} uinst --remove-captures)
  [ ! -e "$T/la/$CLABEL.plist" ] && grep -q "bootout $dom/$(id -u)/$CLABEL" "$STUB_LAUNCHCTL_LOG" && ok "captures job: removed ($o)" || bad "captures job: removed ($o)" "$out"
done
rm -f "$T/ucfg/wharf-runs/launchd-domain"
mkdir -p "$T/own-common"; echo 'x = 1' > "$T/own-common/common.py"
out=$(cd "$T/own-common" && UOS=Darwin uinst --schedule-captures); urc=$?
[ $urc = 0 ] && [ -e "$T/la/$CLABEL.plist" ] && ok "captures job: scheduled from a folder with a common.py of its own" || bad "captures job: scheduled from a folder with a common.py of its own" "$urc $out"
out=$(UOS=Darwin uinst --remove-captures)
# plumb alone, the core gone: the job still comes off
mkdir -p "$T/lone-plumb"; cp -R "$D/install.sh" "$D/lib" "$T/lone-plumb/"; : > "$T/la/$CLABEL.plist"; : > "$STUB_LAUNCHCTL_LOG"
out=$(env -u REGATTA_HOME HOME="$T/lone-plumb" REGATTA_CONFIG="$T/lone-plumb/cfg" PLUMB_OS=Darwin PLUMB_LAUNCH_DIR="$T/la" PLUMB_LAUNCHCTL="$T/launchctl" sh "$T/lone-plumb/install.sh" --remove-captures 2>&1); urc=$?
[ $urc = 0 ] && [ ! -e "$T/la/$CLABEL.plist" ] && grep -q "bootout gui/$(id -u)/$CLABEL" "$STUB_LAUNCHCTL_LOG" && ok "captures job: removed with no core" || bad "captures job: removed with no core" "$urc $out"

# no systemd-launchctl to unload with (wharf-runs absent beside the module): --remove-usage refuses, the plist stays
: > "$T/la/org.example.claude.usage.plist"
# a copy of install.sh with no wharf-runs beside it (as a lone module would sit)
mkdir -p "$T/lone/plumb"; cp "$D/install.sh" "$T/lone/plumb/"
out=$(REGATTA_CONFIG="$T/ucfg" PLUMB_OS=Linux PLUMB_LOG_DIR="$T/ulogs" PLUMB_LAUNCH_DIR="$T/la" PLUMB_LAUNCHCTL= sh "$T/lone/plumb/install.sh" --remove-usage 2>&1); urc=$?
[ "$urc" = 1 ] && [ -e "$T/la/org.example.claude.usage.plist" ] && ok "usage job: --remove-usage with nothing to unload with refuses, says removed nothing" || bad "usage job: --remove-usage, no launchctl" "$urc $out"
rm -f "$T/la/org.example.claude.usage.plist"

# ---- measured reading: keel's heartbeat rows (reads.jsonl), joined at 5 min, one union ----
# W12 is 2026-03-16 to 03-22. Times in the rows end in Z (UTC), as the room's events do; the zone
# of this run is UTC too, so a row's minute and the report's minute are the same one.
RA="$HOME/projects/reada"
rd() {  # file repo who doc hh:mm... — one row per time, on Tuesday 2026-03-17
  f=$1; repo=$2; who=$3; doc=$4; shift 4
  for t in "$@"; do
    printf '{"doc":"%s","repo":"%s","branch":"claude/x","path":"%s/%s","ts":"2026-03-17T%s:00Z","who":"%s"}\n' "$doc" "$repo" "$repo" "$doc" "$t" "$who"
  done >> "$f"
}
rcfg() {  # file [viewer] — a config reading that one reads file
  printf '{"reads": ["%s"], "viewer": "%s"}\n' "$1" "${2:-}" > "$1.cfg"
}

# 8: 09:00, 09:01, 09:02, 09:09, 09:10. The 7-minute gap (09:02 to 09:09) is over the 5-minute join,
# so two runs: [08:59, 09:02] = 3 min and [09:08, 09:10] = 2 min, 5 min in all.
: > "$T/r8.jsonl"
rd "$T/r8.jsonl" "$RA" Quinn docs/a.md 09:00 09:01 09:02 09:09 09:10
rcfg "$T/r8.jsonl"
out=$(runc "$T/r8.jsonl.cfg" --week 2026-W12)
has "8: two runs, 3 + 2 = 5 min (the 7-minute gap is a break), in the reading column and the total" "$out" "| reada | 0 · 0 min | — | — | 5 min | 5 min | 5 min / 5 min | — | — |"
has "8: the header says the reading gap beside the prompt gap" "$out" "total (gap ≤ 20, reading ≤ 5)"
has "8: reading raw, before overlap removal" "$out" "reading raw: 5 min before overlap removal"
has "8: with no viewer set every name is charged and the distinct count is said" "$out" "every name is charged (1 distinct this week)"
has "8: the newest heartbeat's time, in the report's zone" "$out" "newest heartbeat: 2026-03-17 09:10 UTC"
has "8: with no drain this run, a newest row older than 6 h is said" "$out" "No drain this run and the newest heartbeat is"
has "8: what is not measured is said" "$out" "Not measured:"
out=$(runc "$T/r8.jsonl.cfg" --week 2026-W12 --until 2026-03-17T09:02:00)
has "8: a replay cut at 09:02 keeps the first run only (3 min); rows after it did not exist" "$out" "| reada | 0 · 0 min | — | — | 3 min | 3 min |"
printf '{"reads": ["%s"], "read_gap_minutes": 7}\n' "$T/r8.jsonl" > "$T/r8g.cfg"
out=$(runc "$T/r8g.cfg" --week 2026-W12)
has "8: read_gap_minutes 7 joins the runs: [08:59, 09:10] = 11 min" "$out" "| reada | 0 · 0 min | — | — | 11 min | 11 min |"
out=$(runc "$T/none.cfg" --week 2026-W12)
has "8: no reads file at all is said, not fatal" "$out" "Measured reading: no reads file found"

# 9: the same minutes from a second tab, and a second doc of the project in the same minutes: still
# one minute each, so still 5. Raw counts per doc and tab-merged runs: 5 + 5.
rd "$T/r8.jsonl" "$RA" Quinn docs/a.md 09:00 09:01 09:02 09:09 09:10
rd "$T/r8.jsonl" "$RA" Quinn docs/b.md 09:00 09:01 09:02 09:09 09:10
out=$(runc "$T/r8.jsonl.cfg" --week 2026-W12)
has "9: two tabs and two docs in the same minutes are still 5 min" "$out" "| reada | 0 · 0 min | — | — | 5 min | 5 min | 5 min / 5 min | — | — |"
has "9: raw counts each doc's runs: 10 min before overlap removal" "$out" "reading raw: 10 min before overlap removal"

# 10: another viewer's rows (11:00 to 11:10, the same shape: 5 min) are never charged under `viewer`.
: > "$T/r10.jsonl"
rd "$T/r10.jsonl" "$RA" Quinn docs/a.md 09:00 09:01 09:02 09:09 09:10
rd "$T/r10.jsonl" "$RA" Rae docs/a.md 11:00 11:01 11:02 11:09 11:10
rcfg "$T/r10.jsonl" Quinn
out=$(runc "$T/r10.jsonl.cfg" --week 2026-W12)
has "10: under viewer only Quinn's 5 min are charged" "$out" "| reada | 0 · 0 min | — | — | 5 min | 5 min |"
has "10: the other viewer's minutes are counted, not charged: \"other viewers: 5 min\"" "$out" "other viewers: 5 min, never charged"
case "$out" in *Rae*) bad "10: a viewer's name is never printed" "$out" ;; *) ok "10: a viewer's name is never printed" ;; esac
rcfg "$T/r10.jsonl"
out=$(runc "$T/r10.jsonl.cfg" --week 2026-W12)
has "10: with viewer empty both are charged: 10 min" "$out" "| reada | 0 · 0 min | — | — | 10 min | 10 min |"
has "10: and the distinct count is printed" "$out" "every name is charged (2 distinct this week)"

# 11: a repo outside projects_root is a "?" row, as a prompt's cwd would be.
: > "$T/r11.jsonl"
rd "$T/r11.jsonl" /elsewhere/outside Quinn docs/a.md 09:00 09:01 09:02 09:09 09:10
rcfg "$T/r11.jsonl"
out=$(runc "$T/r11.jsonl.cfg" --week 2026-W12)
has "11: a repo outside projects_root reads as \"?\"" "$out" "| ? | 0 · 0 min | — | — | 5 min | 5 min |"
case "$out" in *outside*|*elsewhere*|*a.md*) bad "11: no repo or doc path in the report" "$out" ;; *) ok "11: no repo or doc path in the report" ;; esac

# 12: heartbeats 10:01 .. 10:10 every minute are a run [10:00, 10:10] = 10 min; prompts at 10:05 and
# 10:25 are 20 min at gap 20. Union [10:00, 10:25] = 25 min, not the sum 30. At gap 10 the prompts
# are two points and the total is the reading's 10; at gap 30 it is 25 again.
mkdir -p "$HOME/.claude/projects/-readb"
python3 - "$HOME" <<'PY'
import json, sys
home = sys.argv[1]
rows = [{"type": "user", "uuid": "r12-%d" % i, "sessionId": "s12", "timestamp": ts, "cwd": home + "/projects/readb",
         "entrypoint": "claude-vscode", "origin": {"kind": "human"}, "message": {"role": "user", "content": "line %d" % i}}
        for i, ts in enumerate(["2026-03-17T10:05:00Z", "2026-03-17T10:25:00Z"])]
with open(home + "/.claude/projects/-readb/s12.jsonl", "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
PY
: > "$T/r12.jsonl"
rd "$T/r12.jsonl" "$HOME/projects/readb" Quinn docs/a.md 10:01 10:02 10:03 10:04 10:05 10:06 10:07 10:08 10:09 10:10
rcfg "$T/r12.jsonl"
out=$(runc "$T/r12.jsonl.cfg" --week 2026-W12)
has "12: prompts 10:05 and 10:25 (20 min) with reading 10:00-10:10 (10 min): total 25, not 30" "$out" "| readb | 2 · 20 min | — | — | 10 min | 25 min | 10 min / 25 min | — | — |"
has "12: the overlap is visible: prompts already held 5 min of the reading" "$out" "already held 5 min of the reading"

# A heartbeat run across Sunday midnight is split there, as a prompt gap is: 23:58, 23:59, 00:00,
# 00:01 is the run [23:57, 00:01], 3 min in W12 and 1 min in W13.
: > "$T/r13.jsonl"
printf '{"doc":"docs/a.md","repo":"%s","ts":"2026-03-22T23:58:00Z","who":"Quinn"}\n{"doc":"docs/a.md","repo":"%s","ts":"2026-03-22T23:59:00Z","who":"Quinn"}\n{"doc":"docs/a.md","repo":"%s","ts":"2026-03-23T00:00:00Z","who":"Quinn"}\n{"doc":"docs/a.md","repo":"%s","ts":"2026-03-23T00:01:00Z","who":"Quinn"}\nnot json\n' "$RA" "$RA" "$RA" "$RA" >> "$T/r13.jsonl"
rcfg "$T/r13.jsonl"
out=$(runc "$T/r13.jsonl.cfg" --week 2026-W12)
has "split: Sunday's side of the run, 3 min" "$out" "| reada | 0 · 0 min | — | — | 3 min | 3 min |"
has "split: a line that is not JSON is skipped, said" "$out" "1 unreadable row skipped"
out=$(runc "$T/r13.jsonl.cfg" --week 2026-W13)
has "split: Monday's side, 1 min" "$out" "| reada | 0 · 0 min | — | — | 1 min | 1 min |"

# docs added: n, with a course: m — gamma (the estimated-reading repo above) added docs/a.md and the
# page in W10; a heartbeat on docs/a.md and on two docs that were not added in the week.
: > "$T/r14.jsonl"
printf '{"doc":"docs/a.md","repo":"%s","ts":"2026-03-04T15:00:00Z","who":"Quinn"}\n{"doc":"docs/old.md","repo":"%s","ts":"2026-03-04T15:00:00Z","who":"Quinn"}\n{"doc":"TODO.md","repo":"%s","ts":"2026-03-04T15:00:00Z","who":"Quinn"}\n' "$G" "$G" "$G" >> "$T/r14.jsonl"
printf '{"reads": ["%s"], "chrome": "%s/no-such-chrome", "projects": {"gamma": {}}}\n' "$T/r14.jsonl" "$T" > "$T/r14.cfg"
out=$(runc "$T/r14.cfg" --week 2026-W10)
has "course: of the 2 docs added, 1 has a heartbeat (an excluded doc and an old one do not count)" "$out" "- gamma — docs added: 2; html: 0 rendered, 1 static; with a course: 1"
has "course: the reading column holds the 1 min of the three docs' shared minute; the estimate stays 5 min, reference" "$out" "| gamma | 0 · 0 min | — | — | 1 min | 1 min | 1 min / 1 min | 5 min | — |"

# A run across midnight with a gap over a minute: 23:57 and 00:02 (gap 5) is the run [23:56, 00:02]:
# 4 min in W12, 2 in W13. Rows past the week's end are kept up to one gap, then clipped.
: > "$T/r15.jsonl"
printf '{"doc":"docs/a.md","repo":"%s","ts":"2026-03-22T23:57:00Z","who":"Quinn"}\n{"doc":"docs/a.md","repo":"%s","ts":"2026-03-23T00:02:00Z","who":"Quinn"}\n' "$RA" "$RA" >> "$T/r15.jsonl"
rcfg "$T/r15.jsonl"
out=$(runc "$T/r15.jsonl.cfg" --week 2026-W12)
has "split: a 5-minute gap across midnight keeps Sunday's 4 min" "$out" "| reada | 0 · 0 min | — | — | 4 min | 4 min |"
out=$(runc "$T/r15.jsonl.cfg" --week 2026-W13)
has "split: and Monday's 2" "$out" "| reada | 0 · 0 min | — | — | 2 min | 2 min |"

# An epoch-seconds ts (keel's opens.jsonl writes them so): read as UTC, not skipped.
: > "$T/r16.jsonl"
for e in 1773738000 1773738060 1773738120; do printf '{"doc":"docs/a.md","repo":"%s","ts":%s.5,"who":"Quinn"}\n' "$RA" "$e"; done >> "$T/r16.jsonl"
rcfg "$T/r16.jsonl"
out=$(runc "$T/r16.jsonl.cfg" --week 2026-W12)
has "ts: epoch seconds count — 09:00..09:02 is 3 min" "$out" "| reada | 0 · 0 min | — | — | 3 min | 3 min |"
case "$out" in *unreadable*) bad "ts: and no row is unreadable" "$out" ;; *) ok "ts: and no row is unreadable" ;; esac
printf '{"reads": ["%s"], "read_gap_minutes": 0}\n' "$T/r8.jsonl" > "$T/r8z.cfg"
out=$(runc "$T/r8z.cfg" --week 2026-W12)
has "read_gap_minutes 0 is applied, not read as unset: every heartbeat its own minute, 5 min" "$out" "| reada | 0 · 0 min | — | — | 5 min | 5 min |"
has "and the header says 0" "$out" "reading ≤ 0)"

# Opens without a heartbeat: keel's opens.jsonl beside the reads file names a doc loaded in the week
# that never heartbeat (and one that did, which is not counted).
mkdir -p "$T/st"
rd "$T/st/reads.jsonl" "$RA" Quinn docs/a.md 09:00 09:01
printf '{"doc":"docs/a.md","repo":"%s","ts":1773737940.0}\n{"doc":"docs/b.md","repo":"%s","ts":1773737940.0}\n{"doc":"docs/c.md","repo":"%s","ts":1773737940.0}\n' "$RA" "$RA" "$RA" > "$T/st/opens.jsonl"
rcfg "$T/st/reads.jsonl"
out=$(runc "$T/st/reads.jsonl.cfg" --week 2026-W12)
has "opens: two docs opened without a heartbeat, per project, counts only" "$out" "Opened without a heartbeat (docs): reada 2."
case "$out" in *b.md*|*c.md*) bad "opens: no doc path" "$out" ;; *) ok "opens: no doc path" ;; esac

# ---- the drain: keel sheep drain once at the start of `week`, a stub keel pinned ----
mkdir -p "$T/dleg/bin"
cat > "$T/dleg/bin/keel" <<'STUB'
#!/usr/bin/env python3
import os, sys
open(os.environ["STUB_KEEL_ARGS"], "a").write(" ".join(sys.argv[1:]) + " in " + str(len(os.listdir("."))) + " files\n")
if os.environ.get("STUB_KEEL_RC", "0") != "0":
    sys.stderr.write(os.environ.get("STUB_KEEL_ERR", "") + "\n")
    sys.exit(int(os.environ["STUB_KEEL_RC"]))
# A drain files the room's heartbeats: five rows on Tuesday 2026-03-17.
with open(os.environ["STUB_KEEL_FILE"], "a") as f:
    for t in ("09:00", "09:01", "09:02", "09:09", "09:10"):
        f.write('{"doc":"docs/a.md","repo":"%s","ts":"2026-03-17T%s:00Z","who":"Quinn"}\n' % (os.environ["STUB_KEEL_REPO"], t))
STUB
export STUB_KEEL_ARGS="$T/keel.args" STUB_KEEL_FILE="$T/rd.jsonl" STUB_KEEL_REPO="$RA"
: > "$T/rd.jsonl"
rcfg "$T/rd.jsonl"
dr() {  # [env...] — a run of W12 with the drain on and the stub pinned
  ( cd "$G" && env -u CREW_REPORT_NO_DRAIN CREW_REPORT_KEEL="$T/dleg/bin/keel" "$@" CREW_REPORT_CONFIG="$T/rd.jsonl.cfg" python3 "$D/bin/crew-report" week --week 2026-W12 2>&1 )
}
: > "$STUB_KEEL_ARGS"
out=$(dr CREW_REPORT_NO_DRAIN=1)
[ ! -s "$STUB_KEEL_ARGS" ] && ok "drain: CREW_REPORT_NO_DRAIN=1 does not call keel" || bad "drain: NO_DRAIN skips" "$(cat "$STUB_KEEL_ARGS")"
: > "$T/rd.jsonl"
out=$(dr STUB_KEEL_RC=0)
has "drain: keel is called as 'sheep drain'" "$(cat "$STUB_KEEL_ARGS")" "sheep drain"
has "drain: in an empty folder, not the caller's repo (an old keel reads 'drain' as a doc to deploy)" "$(cat "$STUB_KEEL_ARGS")" "sheep drain in 0 files"
has "drain: a good drain says when it ran" "$out" "drained: "
case "$out" in *"No drain this run"*) bad "drain: no stale line after a good drain" "$out" ;; *) ok "drain: no stale line after a good drain" ;; esac
has "drain: it runs before the file is read — the rows it filed are in this report" "$out" "| reada | 0 · 0 min | — | — | 5 min | 5 min |"
case "$out" in *"drain: failed"*|*"drain: keel"*) bad "drain: a good drain adds no line" "$out" ;; *) ok "drain: a good drain adds no line" ;; esac
out=$(dr STUB_KEEL_RC=1 STUB_KEEL_ERR="memo: drain: no such file")
has "drain: a keel without the subcommand (today's reply) is one line, not a stack trace" "$out" "drain: failed — exit 1: memo: drain: no such file."
has "drain: and the report still prints" "$out" "# crew-report — 2026-W12"
out=$(env -u CREW_REPORT_NO_DRAIN CREW_REPORT_CONFIG="$T/rd.jsonl.cfg" python3 "$D/bin/crew-report" week --week 2026-W12 2>&1)
has "drain: keel not found is one line" "$out" "drain: keel not found."

# ---- review fixes (the /finish review, 2026-10-19) ----
# A fork of a dispatch session (pickup's move): the copied rows carry the fork's sessionId and a
# forked-from record names the source and cutoff; the person's lines after the move count. And a
# /pickup typed with no quoted branch is the person's own, not the prefill. W14: 2026-03-30 on.
mkdir -p "$HOME/projects/forky/.git" "$HOME/.claude/projects/-forky"
python3 - "$HOME" <<'PYF'
import json, sys
home = sys.argv[1]; A = home + "/projects/forky"
def ev(sid, uid, ts, content):
    return {"type": "user", "uuid": uid, "sessionId": sid, "timestamp": ts, "cwd": A, "entrypoint": "cli",
            "origin": {"kind": "human"}, "message": {"role": "user", "content": content}}
rows = [ev("new", "f1", "2026-03-31T09:00:00Z", "You are an unattended session started by dispatch for a branch"),
        ev("new", "f2", "2026-03-31T09:05:00Z", "carry on"),
        {"type": "forked-from", "sessionId": "new", "from": {"sessionId": "old", "host": "h"}, "cutoff": "2026-03-31T09:05:00Z", "records": 2},
        ev("new", "f3", "2026-03-31T10:00:00Z", "my own line after the move"),
        ev("new", "f4", "2026-03-31T10:10:00Z", "<command-name>/pickup</command-name>\n<command-args>next</command-args>")]
with open(home + "/.claude/projects/-forky/new.jsonl", "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
PYF
out=$(run --week 2026-W14)
has "fork: the person's lines after the move count; the inherited dispatch rows do not" "$out" "| forky | 2 · 10 min |"
has "fork: the inherited rows are the source session's machine starts" "$out" "machine starts 2"

# The static fallback: a page that never closes <head>, and a table whose rows are never closed.
python3 - "$D/bin/crew-report" <<'PYH' && ok "html: an unclosed <head> ends at <body>; an unclosed <tr> ends at the next row or the table" || bad "html: unclosed head or row" "see the python error above"
import importlib.machinery as m, importlib.util as u, sys
l = m.SourceFileLoader("cr", sys.argv[1]); s = u.spec_from_loader("cr", l); cr = u.module_from_spec(s); l.exec_module(cr)
assert cr.html_words("<html><head><title>T</title><body><p>one two three four</p></body></html>") == 4.0
assert cr.html_words("<table><tr><td>a b<tr><td>c d</table><p>one two three four</p>") == 6.0
PYH

# An audio root matches whole segments only: /aud is not the start of /audio-other.
python3 - "$D/bin/crew-report" <<'PYA' && ok "audio: a root prefix matches whole path segments" || bad "audio: root prefix boundary" "see the python error above"
import importlib.machinery as m, importlib.util as u, sys
from pathlib import Path
l = m.SourceFileLoader("cr", sys.argv[1]); s = u.spec_from_loader("cr", l); cr = u.module_from_spec(s); l.exec_module(cr)
c = {"audio_roots": {"/aud": "/here"}}
assert cr.audio_path(c, "/aud/x.m4a") == Path("/here/x.m4a"), cr.audio_path(c, "/aud/x.m4a")
assert cr.audio_path(c, "/audio-other/x.m4a") == Path("/audio-other/x.m4a"), cr.audio_path(c, "/audio-other/x.m4a")
PYA

# A zone name, not today's fixed offset: weeks on either side of a DST change meet with no hole.
TZ=America/Los_Angeles python3 - "$D/bin/crew-report" <<'PYZ' && ok "zone: the named zone, so two weeks across a DST change meet" || bad "zone: DST hole" "see the python error above"
import importlib.machinery as m, importlib.util as u, sys
l = m.SourceFileLoader("cr", sys.argv[1]); s = u.spec_from_loader("cr", l); cr = u.module_from_spec(s); l.exec_module(cr)
tz = cr.zone({"tz": ""})
assert cr.week_bounds("2026-W44", tz)[1] == cr.week_bounds("2026-W45", tz)[0]
assert cr.week_bounds("2026-W44", tz)[1].utcoffset() != cr.week_bounds("2026-W43", tz)[0].utcoffset()
PYZ

# reading.include brings an excluded doc back; two repos of one project adding the same path are two docs.
H="$HOME/projects/hrepo"
mkdir -p "$H/docs" "$G/../gamma2"
git -C "$H" init -q -b main
words 200 > "$H/docs/a.md"
git -C "$H" add -A
GIT_AUTHOR_DATE=2026-03-03T12:00:00+00:00 GIT_COMMITTER_DATE=2026-03-03T12:00:00+00:00 git -C "$H" -c commit.gpgsign=false -c user.name=t -c user.email=crew-test commit -q -m add
printf '{"chrome": "%s/no-such-chrome", "projects": {"gamma": {"repos": ["gamma", "hrepo"], "reading": {"include": ["TODO.md"]}}}}\n' "$T" > "$T/inc.json"
out=$(runc "$T/inc.json" --week 2026-W10)
has "reading: include brings TODO.md back, and hrepo's docs/a.md is a doc beside gamma's (2 + 1 + 1)" "$out" "- gamma — docs added: 4"

# Cost: usage-report's keys re-keyed through crew's project_of — a subfolder joins its repo's row.
cat > "$T/usage-report" <<'STUB'
def data_dir():
    return "/nowhere"
import os
def load_rows(c, a, b):
    h = os.environ.get("STUB_HOST", "")
    return [{"project": "alpha/docs", "cost": "1.50", "host": h}, {"project": "alpha", "cost": "2.00", "host": "zz-other"},
            {"project": "~/elsewhere", "cost": "0.25", "host": h}]
STUB
out=$(CREW_REPORT_USAGE_REPORT="$T/usage-report" run --week 2026-W10)
has "cost: a subfolder's cost joins its repo's row" "$out" "| alpha | 3 · 3 min | — | — | — | 3 min | 3 min / 3 min | — | \$3.50"
case "$out" in *'$3.50'*) ok "cost: alpha holds 2.00 + 1.50" ;; *) bad "cost: alpha holds 2.00 + 1.50" "$out" ;; esac
hn=$(printf '%s\n' "$out" | sed -n 's/.*cover this Mac (\([^)]*\)).*/\1/p')
out=$(STUB_HOST="$hn" CREW_REPORT_USAGE_REPORT="$T/usage-report" run --week 2026-W10 --this-host)
has "cost: --this-host keeps this Mac's rows only (1.50 of alpha's 3.50)" "$out" "| alpha | 3 · 3 min | — | — | — | 3 min | 3 min / 3 min | — | \$1.50"
has "cost: and the header says so" "$out" "Cost covers this Mac only (--this-host)."
out=$(run --week 2026-W10)
case "$out" in *"(text #"*) ok "first prompts: a text opening is counted by a digest of its first 40 characters" ;; *) bad "first prompts: text digest" "$out" ;; esac
case "$out" in *"hello"*|*"late on"*) bad "first prompts: no prompt text" "$out" ;; *) ok "first prompts: no prompt text" ;; esac

# ---- the fence (confidential-reach S3): a confidential scope's project counted, never named ------
# A scope over one repo and one inside a group folder; a session in each, opening on a project skill,
# and a recording whose terms name the repo. Every name here is made up.
mkdir -p "$HOME/projects/zeta-vault/.git" "$HOME/projects/grp/inner/.git" "$HOME/.claude/projects/-zeta" "$T/znotes"
printf '{"repos": {"zeta-vault": {}, "grp/inner": {}, "alpha": {}}, "scopes": {"s-secret": {"repos": ["zeta-vault", "grp/inner"], "confidential": true}}}\n' > "$T/zrepos.json"
printf '{"repos": {"zeta-vault": {}}, "scopes": <<<<<<< HEAD\n' > "$T/ztorn.json"
# the anchor is a real checkout, so keep_untracked writes its own exclude, never one of a repo above $T
git init -q "$HOME/projects/zeta-vault"
python3 - "$HOME" <<'PYZ'
import json, sys
home = sys.argv[1]
def ev(n, sid, ts, cwd, content):
    return {"type": "user", "uuid": "z%02d" % n, "sessionId": sid, "timestamp": ts, "cwd": cwd, "entrypoint": "claude-vscode",
            "origin": {"kind": "human"}, "message": {"role": "user", "content": content}}
Z, G = home + "/projects/zeta-vault", home + "/projects/grp"
rows = [ev(1, "z1", "2026-03-03T09:00:00Z", Z, "<command-name>/zeta-deploy</command-name>\n<command-args></command-args>"),
        ev(2, "z1", "2026-03-03T09:06:00Z", Z, "tune the zeta vault"),
        ev(3, "z2", "2026-03-03T15:00:00Z", G, "grp folder chat"),
        ev(4, "z2", "2026-03-03T15:04:00Z", G, "more grp chat")]
with open(home + "/.claude/projects/-zeta/z.jsonl", "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
PYZ
printf -- '---\nrecorded: 2026-03-03 09:03\naudio: /aud/one.m4a\ntitle: Quartz plan\n---\nquartz notes\n' > "$T/znotes/q.md"
cat > "$T/zc.json" <<EOF
{"notes": "$T/znotes", "audio_roots": {"/aud": "$T/audio"}, "chrome": "$T/no-such-chrome", "projects": {"zeta-vault": {"terms": ["quartz"]}}}
EOF
ZNAMES="zeta|grp|quartz|Quartz"
out0=$(runc "$T/zc.json" --week 2026-W10)
case "$out0" in *"| zeta-vault |"*"/zeta-deploy"*) ok "fence: no registry — the fixture's names are in the report (the case can see them)" ;; *) bad "fence: no registry shows the names" "$out0" ;; esac
out=$(CLAUDE_REPOS_JSON="$T/zrepos.json" runc "$T/zc.json" --week 2026-W10)
if printf '%s\n' "$out" | grep -qE "$ZNAMES"; then bad "fence: the scope's repo, its group folder, its skill and its recording's project in no line" "$out"
else ok "fence: the scope's repo, its group folder, its skill and its recording's project in no line"; fi
# The scope's repo and its group folder are one row (crew-report-scope-rows): each figure their sum.
has "fence: the scope's repo and its group folder read as one row, (confidential #1)" "$out" "| (confidential #1) | 4 · 10 min | — | 1 · 1 min | — | 10 min | 10 min / 10 min |"
lacks "fence: one row for the scope, no second number" "$out" "(confidential #2)"
has "fence: an open project is named as before" "$out" "| alpha |"
has "fence: its recording counted under the scope's row" "$out" "Recordings counted: (confidential #1) 1 file"
has "fence: sessions opening in it count under the scope's row among the first prompts" "$out" "(confidential #1) 2"
all0=$(printf '%s\n' "$out0" | grep '^| \*\*all\*\*'); all1=$(printf '%s\n' "$out" | grep '^| \*\*all\*\*')
[ -n "$all0" ] && [ "$all0" = "$all1" ] && ok "fence: every total is the unfenced one" || bad "fence: totals unchanged" "$all0
$all1"
# confidential_rows "repo": today's rows, one numbered row per project, the openings as one (confidential)
python3 -c 'import json,sys; c=json.load(open(sys.argv[1])); c["confidential_rows"]="repo"; json.dump(c, open(sys.argv[2],"w"))' "$T/zc.json" "$T/zcr.json"
outr=$(CLAUDE_REPOS_JSON="$T/zrepos.json" runc "$T/zcr.json" --week 2026-W10)
has "fence, repo rows: the repo's row its own" "$outr" "| (confidential #1) | 2 · 6 min | — | 1 · 1 min |"
has "fence, repo rows: the group folder's row too, numbered apart" "$outr" "| (confidential #2) | 2 · 4 min |"
has "fence, repo rows: a session opening in it reads (confidential)" "$outr" "(confidential) 2"
python3 -c 'import json,sys; c=json.load(open(sys.argv[1])); c["confidential_rows"]="repo"; c["reports"]=sys.argv[3]; json.dump(c, open(sys.argv[2],"w"))' "$T/zc.json" "$T/zcrw.json" "$T/zreports-r"
CLAUDE_REPOS_JSON="$T/zrepos.json" runc "$T/zcrw.json" --week 2026-W10 --write > /dev/null
has "fence, repo rows: the node report says a numbered row each, not one row" "$(cat "$HOME/projects/zeta-vault/reports/crew/2026-W10.md" 2>&1)" "counts them in every total, a numbered row each"
rm_own "$HOME/projects/zeta-vault/reports"
allr=$(printf '%s\n' "$outr" | grep '^| \*\*all\*\*')
[ "$all0" = "$allr" ] && ok "fence, repo rows: the same totals" || bad "fence, repo rows: totals" "$all0
$allr"
if printf '%s\n' "$outr" | grep -qE "$ZNAMES"; then bad "fence, repo rows: no name" "$outr"; else ok "fence, repo rows: no name"; fi
python3 -c 'import json,sys; c=json.load(open(sys.argv[1])); c["confidential_rows"]="per-repo"; json.dump(c, open(sys.argv[2],"w"))' "$T/zc.json" "$T/zcx.json"
outx=$(CLAUDE_REPOS_JSON="$T/zrepos.json" runc "$T/zcx.json" --week 2026-W10); rx=$?
[ "$rx" != 0 ] && has "fence: a confidential_rows that is neither value stops the run, saying so" "$outx" "confidential_rows is 'per-repo', not one of scope, repo" \
  || bad "fence: an unknown confidential_rows exits non-zero" "$outx"
# two confidential scopes: a row each; a scope that is not confidential: its repos named, a row each
printf '{"repos": {"zeta-vault": {}, "grp/inner": {}, "alpha": {}, "beta": {}}, "scopes": {"s-one": {"repos": ["zeta-vault"], "confidential": true}, "s-two": {"repos": ["grp/inner"], "confidential": true}, "s-open": {"repos": ["alpha", "beta"]}}}\n' > "$T/z2repos.json"
out2=$(CLAUDE_REPOS_JSON="$T/z2repos.json" runc "$T/zc.json" --week 2026-W10)
has "fence: two confidential scopes, two rows (the first)" "$out2" "| (confidential #1) | 2 · 6 min | — | 1 · 1 min |"
has "fence: two confidential scopes, two rows (the second)" "$out2" "| (confidential #2) | 2 · 4 min |"
has "fence: an open scope's repos stay named, alpha" "$out2" "| alpha | 4 · 8 min |"
has "fence: an open scope's repos stay named, beta" "$out2" "| beta | 1 · 10 min |"
all3=$(printf '%s\n' "$out2" | grep '^| \*\*all\*\*')
[ "$all0" = "$all3" ] && ok "fence: two scopes, the same totals" || bad "fence: two scopes' totals" "$all0
$all3"
# the scope's own report in its node: --write puts the named breakdown under its anchor, the shared file names nothing
python3 -c 'import json,sys; c=json.load(open(sys.argv[1])); c["reports"]=sys.argv[3]; json.dump(c, open(sys.argv[2],"w"))' "$T/zc.json" "$T/zcw.json" "$T/zreports"
outw=$(CLAUDE_REPOS_JSON="$T/zrepos.json" runc "$T/zcw.json" --week 2026-W10 --write)
NODE="$HOME/projects/zeta-vault/reports/crew/2026-W10.md"
has "node: --write says a scope's report went to its node, naming nothing" "$outw" "confidential scope 1: its report written in its node"
if printf '%s\n' "$outw" | grep -qE "$ZNAMES|s-secret"; then bad "node: the job's lines name no scope, path or repo" "$outw"; else ok "node: the job's lines name no scope, path or repo"; fi
if [ -f "$NODE" ]; then
  nr=$(cat "$NODE")
  has "node: the scope's repo by name" "$nr" "| zeta-vault | 2 · 6 min | — | 1 · 1 min |"
  has "node: it says the shared report counts them as one row" "$nr" "counts them in every total, as one row"
  has "node: its group folder by name" "$nr" "| grp | 2 · 4 min |"
  has "node: its own total, the shared row's figure" "$nr" "| **all** | 4 | — | 1 · 1 min | — | **10 min** |"
  has "node: its openings by name" "$nr" "/zeta-deploy 1"
  lacks "node: no open project in it" "$nr" "alpha"
  lacks "node: none of the week's other lines" "$nr" "Not counted:"
else bad "node: the report is in the anchor's reports/crew" "$(find "$HOME/projects/zeta-vault" 2>&1)"; fi
[ -f "$HOME/projects/zeta-vault/reports/crew/latest.md" ] && bad "node: a past week writes no latest.md" "" || ok "node: a past week writes no latest.md"
if grep -qE "$ZNAMES" "$T/zreports/2026-W10.md"; then bad "node: the shared file names nothing" "$(cat "$T/zreports/2026-W10.md")"; else ok "node: the shared file names nothing"; fi
CLAUDE_REPOS_JSON="$T/zrepos.json" runc "$T/zcw.json" --week 2026-W10 --write > /dev/null
nx=$(grep -cxF '/reports/crew/' "$HOME/projects/zeta-vault/.git/info/exclude" 2>/dev/null)
[ "$nx" = 1 ] && ok "node: the anchor's checkout ignores its reports, one exclude line over two writes" || bad "node: one exclude line" "$(cat "$HOME/projects/zeta-vault/.git/info/exclude" 2>&1)"
[ -z "$(git -C "$HOME/projects/zeta-vault" status --porcelain 2>&1)" ] && ok "node: the anchor's checkout reads clean beside its reports" || bad "node: the checkout reads clean" "$(git -C "$HOME/projects/zeta-vault" status --porcelain 2>&1)"
git init -q "$T/other-repo"
CLAUDE_REPOS_JSON="$T/zrepos.json" GIT_DIR="$T/other-repo/.git" runc "$T/zcw.json" --week 2026-W10 --write > /dev/null
grep -q 'reports/crew' "$T/other-repo/.git/info/exclude" 2>/dev/null && bad "node: a hook's GIT_DIR gets no exclude line of the node" "$(cat "$T/other-repo/.git/info/exclude")" || ok "node: a hook's GIT_DIR gets no exclude line of the node"
rm_own "$HOME/projects/zeta-vault/reports"
CLAUDE_REPOS_JSON="$T/zrepos.json" runc "$T/zcw.json" --week 2026-W10 > /dev/null
[ -e "$NODE" ] && bad "node: a run without --write writes no node report" "" || ok "node: a run without --write writes no node report"
outt=$(CLAUDE_REPOS_JSON="$T/ztorn.json" runc "$T/zcw.json" --week 2026-W10 --write)
has "node: a torn registry writes no node report and says so" "$outt" "the registry cannot be read — no confidential scope's report written"
[ -d "$HOME/projects/zeta-vault/reports" ] && bad "node: torn, nothing under the anchor" "" || ok "node: torn, nothing under the anchor"
mkdir -p "$T/elsewhere"; mkdir -p "$HOME/projects/zeta-vault/reports"; ln -s "$T/elsewhere" "$HOME/projects/zeta-vault/reports/crew"
outl=$(CLAUDE_REPOS_JSON="$T/zrepos.json" runc "$T/zcw.json" --week 2026-W10 --write)
has "node: a reports folder that resolves outside the node is refused" "$outl" "its reports folder resolves outside its node — refused"
[ -z "$(ls "$T/elsewhere")" ] && ok "node: and nothing written through the link" || bad "node: written through the link" "$(ls "$T/elsewhere")"
rm_own "$HOME/projects/zeta-vault/reports"
printf '{"repos": {"zeta-vault": {}, "grp/inner": {}, "alpha": {}}, "scopes": {"s-one": {"repos": ["zeta-vault", "grp/inner"], "confidential": true}, "s-two": {"repos": ["zeta-vault"], "confidential": true}}}\n' > "$T/zsrepos.json"
outs=$(CLAUDE_REPOS_JSON="$T/zsrepos.json" runc "$T/zcw.json" --week 2026-W10 --write)
has "node: a first repo two confidential scopes share is refused as either's node" "$outs" "confidential scope 1: its reports folder resolves outside its node — refused"
[ -e "$NODE" ] && bad "node: shared anchor, nothing written into it" "$(cat "$NODE")" || ok "node: shared anchor, nothing written into it"
rm_own "$HOME/projects/zeta-vault/reports"
# a scope entry written as an absolute path counts as its key (scope_keys): the group folder holding a
# checkout of each of two scopes is its own row and in neither node; a scope listing its one repo so has a node
mkdir -p "$HOME/projects/grp/other/.git"
printf '{"repos": {"zeta-vault": {}, "grp/inner": {}, "grp/other": {}, "alpha": {}}, "scopes": {"s-one": {"repos": ["zeta-vault", "grp/inner"], "confidential": true}, "s-two": {"repos": ["%s/projects/grp/other"], "confidential": true}}}\n' "$HOME" > "$T/zarepos.json"
CLAUDE_REPOS_JSON="$T/zarepos.json" runc "$T/zcw.json" --week 2026-W10 --write > /dev/null
outa=$(cat "$T/zreports/2026-W10.md")
has "node, absolute entry: the scope's repo its row" "$outa" "| (confidential #1) | 2 · 6 min | — | 1 · 1 min |"
has "node, absolute entry: a group folder of two scopes its own row" "$outa" "| (confidential #2) | 2 · 4 min |"
lacks "node, absolute entry: the group folder in neither node" "$(cat "$NODE" 2>&1)" "| grp |"
rm_own "$HOME/projects/zeta-vault/reports"
printf '{"repos": {"zeta-vault": {}, "alpha": {}}, "scopes": {"s-abs": {"repos": ["%s/projects/zeta-vault"], "confidential": true}}}\n' "$HOME" > "$T/zabs.json"
outb=$(CLAUDE_REPOS_JSON="$T/zabs.json" runc "$T/zcw.json" --week 2026-W10 --write)
has "node, absolute entry: a scope listing its one repo by path writes its node" "$outb" "confidential scope 1: its report written in its node"
has "node, absolute entry: its repo by name there" "$(cat "$NODE" 2>&1)" "| zeta-vault | 2 · 6 min |"
rm_own "$HOME/projects/zeta-vault/reports"
# an absolute glob takes the registry's keys as entry_takes does: the scope's anchor is found, and the node
# guard (the core's gather_fence(scope=…), which reads no absolute glob yet: issue [fence-abs-glob]) refuses
# it, saying so: closed, never silent
printf '{"repos": {"zeta-vault": {}, "alpha": {}}, "scopes": {"s-ag": {"repos": ["%s/projects/zeta-*"], "confidential": true}}}\n' "$HOME" > "$T/zag.json"
outg=$(CLAUDE_REPOS_JSON="$T/zag.json" runc "$T/zcw.json" --week 2026-W10 --write)
has "node, absolute glob: the scope's node is judged, and refused while the core's guard reads no such glob" "$outg" "confidential scope 1: its reports folder resolves outside its node — refused"
[ -e "$NODE" ] && bad "node, absolute glob: nothing written" "$(cat "$NODE")" || ok "node, absolute glob: nothing written"
rm_own "$HOME/projects/zeta-vault/reports"
# a scope with rows and no repo the registry lists here says so, naming nothing
printf '{"repos": {"alpha": {}}, "scopes": {"s-un": {"repos": ["zeta-vault"], "confidential": true}}}\n' > "$T/zgone.json"
outn=$(CLAUDE_REPOS_JSON="$T/zgone.json" runc "$T/zcw.json" --week 2026-W10 --write)
has "node: a scope with rows and no listed repo says its report is not written" "$outn" "confidential scope 1: no repo of it in the registry here — its report not written"
rm_own "$HOME/projects/zeta-vault/reports"
# one registry read: the rows' scopes are the nodes' scopes, so a torn first read writes no node, even
# where a later read would be whole (an idle-week write over a week with rows)
CLAUDE_REPOS_JSON="$T/zabs.json" runc "$T/zcw.json" --week 2026-W10 --write > /dev/null
cat > "$T/onepass.py" <<'PYO'
import importlib.machinery, importlib.util, os
ld = importlib.machinery.SourceFileLoader("crew_report", os.environ["CR_TOOL"])
spec = importlib.util.spec_from_loader("crew_report", ld); cr = importlib.util.module_from_spec(spec); ld.exec_module(cr)
real = cr.week_data
def torn_first(*a, **k):   # the week's one read found the registry torn: every fenced project, no scope
    d = real(*a, **k)
    d["registry"] = (None, True)
    d["scopes"] = {p: (None if s is None else frozenset()) for p, s in d["scopes"].items()}
    return d
cr.week_data = torn_first
cr.main(["week", "--week", "2026-W10", "--write"])
PYO
outo=$(CR_TOOL="$D/bin/crew-report" CLAUDE_REPOS_JSON="$T/zabs.json" CREW_REPORT_CONFIG="$T/zcw.json" CREW_REPORT_AFINFO="$T/afinfo" python3 "$T/onepass.py" 2>&1)
has "node, one read: a torn first read writes no node report and says so" "$outo" "the registry cannot be read — no confidential scope's report written"
has "node, one read: the week's file with rows stands" "$(cat "$NODE" 2>&1)" "| zeta-vault | 2 · 6 min |"
rm_own "$HOME/projects/zeta-vault/reports"
# one registry read in the node guard too: a shared anchor stays refused even if a later scope_registry
# or read_registry call would see a tear (fix round 2026-11-24, finding 1 / D1)
cat > "$T/oneguard.py" <<'PYG'
import importlib.machinery, importlib.util, os
ld = importlib.machinery.SourceFileLoader("crew_report", os.environ["CR_TOOL"])
spec = importlib.util.spec_from_loader("crew_report", ld); cr = importlib.util.module_from_spec(spec); ld.exec_module(cr)
reads, sr = [0], [0]
orig_read = cr.common.read_registry
def one_read(*a, **k):
    reads[0] += 1
    return orig_read(*a, **k) if reads[0] == 1 else (None, True)
def torn_sr(*a, **k):
    sr[0] += 1
    return {}, {}
cr.common.read_registry = one_read
cr.common.scope_registry = torn_sr
cr.main(["week", "--week", "2026-W10", "--write"])
print(f"reads={reads[0]} sr={sr[0]}")
PYG
outg1=$(CR_TOOL="$D/bin/crew-report" CLAUDE_REPOS_JSON="$T/zsrepos.json" CREW_REPORT_CONFIG="$T/zcw.json" CREW_REPORT_AFINFO="$T/afinfo" python3 "$T/oneguard.py" 2>&1)
has "node, one read: shared anchor refused without re-reading the registry" "$outg1" "confidential scope 1: its reports folder resolves outside its node — refused"
has "node, one read: registry read once total, scope_registry never called" "$outg1" "reads=1 sr=0"
[ -e "$NODE" ] && bad "node, one read: nothing written into shared anchor" "$(cat "$NODE")" || ok "node, one read: nothing written into shared anchor"
rm_own "$HOME/projects/zeta-vault/reports"
# an anchor without .git inside an enclosing open repo above PROJECTS leaves the enclosing exclude untouched
# (fix round 2026-11-24, finding 2)
mkdir -p "$T/encl/projects/zeta-vault" "$T/encl/.claude/projects/-zeta"
git init -q "$T/encl"
python3 - "$T/encl" <<'PYE'
import json, sys
box = sys.argv[1]
def ev(n, ts):
    return {"type": "user", "uuid": "e%02d" % n, "sessionId": "ez1", "timestamp": ts,
            "cwd": box + "/projects/zeta-vault", "entrypoint": "claude-vscode",
            "origin": {"kind": "human"}, "message": {"role": "user", "content": "note"}}
with open(box + "/.claude/projects/-zeta/z.jsonl", "w") as f:
    for n, ts in ((1, "2026-03-03T09:00:00Z"), (2, "2026-03-03T09:06:00Z")):
        f.write(json.dumps(ev(n, ts)) + "\n")
PYE
printf '{"repos": {"zeta-vault": {}}, "scopes": {"s-secret": {"repos": ["zeta-vault"], "confidential": true}}}\n' > "$T/encl-r.json"
printf '{"projects_root": "%s/projects", "reports": "%s/encl-reports", "chrome": "%s/no-such-chrome"}\n' "$T/encl" "$T" "$T" > "$T/encl-c.json"
oute=$(HOME="$T/encl" CLAUDE_REPOS_JSON="$T/encl-r.json" runc "$T/encl-c.json" --week 2026-W10 --write)
has "node, no .git: unprotected report refused" "$oute" "confidential scope 1: ignore protection could not be verified — its report not written"
[ -e "$T/encl/projects/zeta-vault/reports" ] && bad "node, no .git: no named report folder created" "$oute" || ok "node, no .git: no named report folder created"
grep -qE 'zeta-vault|reports/crew' "$T/encl/.git/info/exclude" 2>/dev/null \
  && bad "node, no .git: enclosing open repo exclude stayed untouched" "$(cat "$T/encl/.git/info/exclude")" \
  || ok "node, no .git: enclosing open repo exclude stayed untouched"
# a linked absolute spelling of a registry key matches via entry_takes and writes its node report
# (fix round 2026-11-24, finding 3)
mkdir -p "$T/srv/vault-link" "$T/lnk-box/projects" "$T/lnk-box/.claude/projects/-srv"
git init -q "$T/srv/vault-link"
ln -s "$T/srv" "$T/lnk"
python3 - "$T/lnk-box" "$T/srv/vault-link" <<'PYL'
import json, sys
box, repo = sys.argv[1], sys.argv[2]
def ev(n, ts):
    return {"type": "user", "uuid": "l%02d" % n, "sessionId": "lz1", "timestamp": ts,
            "cwd": repo, "entrypoint": "claude-vscode",
            "origin": {"kind": "human"}, "message": {"role": "user", "content": "note"}}
with open(box + "/.claude/projects/-srv/s.jsonl", "w") as f:
    for n, ts in ((1, "2026-03-03T09:00:00Z"), (2, "2026-03-03T09:05:00Z")):
        f.write(json.dumps(ev(n, ts)) + "\n")
PYL
printf '{"repos": {"%s/srv/vault-link": {}}, "scopes": {"s-lnk": {"repos": ["%s/lnk/vault-link"], "confidential": true}}}\n' "$T" "$T" > "$T/zlnk-r.json"
printf '{"projects_root": "%s/srv", "reports": "%s/zlnk-reports", "chrome": "%s/no-such-chrome"}\n' "$T" "$T" "$T" > "$T/zlnk-c.json"
outlk=$(HOME="$T/lnk-box" CLAUDE_REPOS_JSON="$T/zlnk-r.json" runc "$T/zlnk-c.json" --week 2026-W10 --write)
has "node, linked abs key: scope_keys finds the repo and writes its node" "$outlk" "confidential scope 1: its report written in its node"
lacks "node, linked abs key: does not say no repo in registry" "$outlk" "no repo of it in the registry here"
has "node, linked abs key: repo named in its node report" "$(cat "$T/srv/vault-link/reports/crew/2026-W10.md" 2>&1)" "| vault-link | 2 · 5 min |"
grep -qxF '/reports/crew/' "$T/srv/vault-link/.git/info/exclude" 2>/dev/null \
  && ok "node, linked abs key: anchor checkout excludes reports/crew" \
  || bad "node, linked abs key: anchor exclude" "$(cat "$T/srv/vault-link/.git/info/exclude" 2>&1)"
# a shared anchor claimed by another confidential scope via an absolute glob is refused too
printf '{"repos": {"zeta-vault": {}, "grp/inner": {}, "alpha": {}}, "scopes": {"s-one": {"repos": ["zeta-vault", "grp/inner"], "confidential": true}, "s-two": {"repos": ["%s/projects/zeta-*"], "confidential": true}}}\n' "$HOME" > "$T/zsag.json"
outsag=$(CLAUDE_REPOS_JSON="$T/zsag.json" runc "$T/zcw.json" --week 2026-W10 --write)
has "node, shared via abs glob: anchor refused when another scope claims it via absolute glob" "$outsag" "confidential scope 1: its reports folder resolves outside its node — refused"
[ -e "$NODE" ] && bad "node, shared via abs glob: nothing written into shared anchor" "$(cat "$NODE")" || ok "node, shared via abs glob: nothing written into shared anchor"
rm_own "$HOME/projects/zeta-vault/reports"
# a symlinked non-repo anchor pointing outside PROJECTS into an enclosing open repo leaves that repo's exclude untouched
mkdir -p "$T/encl-out/real-vault" "$T/encl-sym/projects" "$T/encl-sym/.claude/projects/-zeta"
git init -q "$T/encl-out"
ln -s "$T/encl-out/real-vault" "$T/encl-sym/projects/zeta-vault"
python3 - "$T/encl-sym" <<'PYS'
import json, sys
box = sys.argv[1]
def ev(n, ts):
    return {"type": "user", "uuid": "s%02d" % n, "sessionId": "sz1", "timestamp": ts,
            "cwd": box + "/projects/zeta-vault", "entrypoint": "claude-vscode",
            "origin": {"kind": "human"}, "message": {"role": "user", "content": "note"}}
with open(box + "/.claude/projects/-zeta/z.jsonl", "w") as f:
    for n, ts in ((1, "2026-03-03T09:00:00Z"), (2, "2026-03-03T09:06:00Z")):
        f.write(json.dumps(ev(n, ts)) + "\n")
PYS
printf '{"repos": {"zeta-vault": {}}, "scopes": {"s-secret": {"repos": ["zeta-vault"], "confidential": true}}}\n' > "$T/encl-sym-r.json"
printf '{"projects_root": "%s/projects", "reports": "%s/encl-sym-reports", "chrome": "%s/no-such-chrome"}\n' "$T/encl-sym" "$T" "$T" > "$T/encl-sym-c.json"
outes=$(HOME="$T/encl-sym" CLAUDE_REPOS_JSON="$T/encl-sym-r.json" runc "$T/encl-sym-c.json" --week 2026-W10 --write)
has "node, symlinked no .git: unprotected report refused" "$outes" "confidential scope 1: ignore protection could not be verified — its report not written"
[ -e "$T/encl-out/real-vault/reports" ] && bad "node, symlinked no .git: no named report folder created" "$outes" || ok "node, symlinked no .git: no named report folder created"
grep -qE 'real-vault|reports/crew' "$T/encl-out/.git/info/exclude" 2>/dev/null \
  && bad "node, symlinked no .git: enclosing open repo exclude stayed untouched" "$(cat "$T/encl-out/.git/info/exclude")" \
  || ok "node, symlinked no .git: enclosing open repo exclude stayed untouched"
git init -q "$T/encl-out/real-vault"
HOME="$T/encl-sym" CLAUDE_REPOS_JSON="$T/encl-sym-r.json" runc "$T/encl-sym-c.json" --week 2026-W10 --write > /dev/null
grep -qxF '/reports/crew/' "$T/encl-out/real-vault/.git/info/exclude" 2>/dev/null \
  && ok "node, symlinked real .git: target repo still gets its own exclude" \
  || bad "node, symlinked real .git: target repo exclude" "$(cat "$T/encl-out/real-vault/.git/info/exclude" 2>&1)"
# Unregistered parent entries still own a node's anchor or destination; linked group folders
# must reveal every scope they contain before a named node report is rendered.
python3 - "$T" <<'PYCROSS'
import json, subprocess, sys
from pathlib import Path
tmp = Path(sys.argv[1])
def setup(name, repos, sessions, projects):
    box = tmp / name
    root = box / "projects"
    for repo in repos:
        folder = root / repo
        folder.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(folder)], check=True)
    trans = box / ".claude" / "projects" / "-fixture"
    trans.mkdir(parents=True)
    # a few seconds apart: prompts of two sessions in the same second are a launcher's
    for late, (sid, repo, minutes) in enumerate(sessions):
        with (trans / (sid + ".jsonl")).open("w") as f:
            for n, minute in enumerate((0, minutes)):
                row = {"type": "user", "uuid": sid + str(n), "sessionId": sid,
                       "timestamp": f"2026-03-03T09:{minute:02d}:{late * 5:02d}Z", "cwd": str(root / repo),
                       "entrypoint": "claude-vscode", "origin": {"kind": "human"},
                       "message": {"role": "user", "content": "<command-name>/group-open</command-name>" if sid == "mixed" else "fixture note"}}
                f.write(json.dumps(row) + "\n")
    cfg = {"projects_root": str(root), "reports": str(box / "reports"), "projects": projects,
           "chrome": str(tmp / "no-such-chrome"), "cache": "", "reads": []}
    (box / "config.json").write_text(json.dumps(cfg))
    return box, root
box, root = setup("parent-box", ["team/anchor", "private-work"], [("parent", "private-work", 5)], {})
(root / "alias").symlink_to(root / "team", target_is_directory=True)
for variant, parent, registered in (("unregistered", "team", False), ("registered", "team", True),
                                    ("absolute", str(root / "team"), False),
                                    ("destination", "team/anchor/reports", False),
                                    ("linked", "alias/anchor", False), ("linked-parent", "alias", False),
                                    ("linked-absolute", str(root / "alias/anchor"), False),
                                    ("linked-glob", "alias/*", False),
                                    ("linked-absolute-glob", str(root / "alias/*"), False),
                                    ("linked-destination", "alias/anchor/reports", False),
                                    ("linked-destination-glob", "alias/*/reports", False),
                                    ("linked-unrelated", "alias/neighbor", False),
                                    ("linked-unrelated-glob", "alias/neighbor-*", False)):
    repos = {"team/anchor": {}, "private-work": {}}
    if registered:
        repos["team"] = {}
    reg = {"repos": repos, "scopes": {
        "s-owner": {"repos": ["team/anchor", "private-work"], "confidential": True},
        "s-other": {"repos": [parent], "confidential": True}}}
    (box / (variant + ".json")).write_text(json.dumps(reg))
box, root = setup("group-box", ["anchor-a", "a-work", "team/b-work", "mixed"],
                  [("own", "a-work", 2), ("mixed", "mixed", 5)],
                  {"mixed": {"repos": ["a-work", "linked-group"]}})
(root / "linked-group").symlink_to(root / "team", target_is_directory=True)
reg = {"repos": {"anchor-a": {}, "a-work": {}, "team/b-work": {}}, "scopes": {
    "s-owner": {"repos": ["anchor-a", "a-work"], "confidential": True},
    "s-other": {"repos": ["team/b-work"], "confidential": True}}}
(box / "registry.json").write_text(json.dumps(reg))
for variant, entry in (("unregistered", "team/b-work"), ("linked", "linked-group/b-work"),
                       ("absolute", str(root / "team/b-work")), ("glob", "team/b-*"),
                       ("glob-linked", "linked-group/b-*"), ("glob-absolute", str(root / "team/b-*")),
                       ("glob-class", "team/[bc]-work"), ("glob-question", "team?b-work")):
    other = json.loads(json.dumps(reg))
    del other["repos"]["team/b-work"]
    other["scopes"]["s-other"]["repos"] = [entry]
    (box / (variant + ".json")).write_text(json.dumps(other))
cfg = json.loads((box / "config.json").read_text())
cfg["projects"]["mixed"]["repos"] = ["a-work", "team"]
(box / "resolved.json").write_text(json.dumps(cfg))
for variant, entry in (("glob-unrelated", "elsewhere/b-*"), ("glob-neighbor", "team?"),
                       ("glob-leading", "*-nothing")):
    other = json.loads(json.dumps(reg))
    other["scopes"]["s-other"]["repos"] = [entry]
    (box / (variant + ".json")).write_text(json.dumps(other))
del reg["scopes"]["s-other"]
reg["scopes"]["s-owner"]["repos"].append("team/b-work")
(box / "single.json").write_text(json.dumps(reg))
# An unregistered literal entry can resolve to the configured repo, or an ancestor of it,
# without either spelling being a registered root.
box, root = setup("alias-box", ["anchor-a", "a-work", "b-work", "mixed"],
                  [("own", "a-work", 2), ("mixed", "mixed", 5)],
                  {"mixed": {"repos": ["a-work", "b-work"]}})
(root / "alias-b").symlink_to(root / "b-work", target_is_directory=True)
(root / "b-work/nested").mkdir()
reg = {"repos": {"anchor-a": {}, "a-work": {}}, "scopes": {
    "s-owner": {"repos": ["anchor-a", "a-work"], "confidential": True},
    "s-other": {"repos": ["alias-b"], "confidential": True}}}
(box / "registry.json").write_text(json.dumps(reg))
cfg = json.loads((box / "config.json").read_text())
for variant, path in (("lexical", "alias-b"), ("resolved", "b-work"), ("nested", "b-work/nested")):
    cfg["projects"]["mixed"]["repos"] = ["a-work", path]
    (box / (variant + ".json")).write_text(json.dumps(cfg))
# A nested anchor is owned by a real checkout below PROJECTS. Its bracket path must be literal
# in info/exclude, and a higher-precedence .gitignore must be allowed to make protection fail.
box, root = setup("bracket-box", ["outer"], [("bracket", "outer/team[1]/anchor", 5)], {})
(root / "outer/team[1]/anchor").mkdir(parents=True)
reg = {"repos": {"outer/team[1]/anchor": {}}, "scopes": {
    "s-owner": {"repos": ["outer/team*/anchor"], "confidential": True}}}
(box / "registry.json").write_text(json.dumps(reg))
# A worktree outside its checkout and PROJECTS is still a root of its owning scope. A mixed
# project naming only the containing group must stay out of both scopes' named reports.
box, root = setup("worktree-box", ["anchor-a", "a-work", "anchor-b", "b-work", "mixed"],
                  [("own-a", "a-work", 2), ("own-b", "b-work", 3), ("mixed", "mixed", 5)],
                  {"mixed": {"repos": ["a-work", str(tmp / "worktree-box/holding")]}})
subprocess.run(["git", "-C", str(root / "b-work"), "-c", "user.name=Fixture",
                "-c", "user.email=fixture", "commit", "-q", "--allow-empty", "-m", "seed"], check=True)
subprocess.run(["git", "-C", str(root / "b-work"), "worktree", "add", "-q", "-b", "topic-b",
                str(box / "holding/b-topic")], check=True)
(root / "linked-holding").symlink_to(box / "holding", target_is_directory=True)
(root / "alias-b").symlink_to(root / "b-work", target_is_directory=True)
(root / "alias-[b]").symlink_to(root / "b-work", target_is_directory=True)
# subfolders with no .git of their own, which a glob may take instead of the checkout
(root / "b-work/sub1").mkdir()
(root / "b-work/src").mkdir()
# a checkout nested below that subfolder, its worktree outside, and a folder in it the glob takes too
lib = root / "b-work/src/lib"
lib.mkdir()
subprocess.run(["git", "init", "-q", str(lib)], check=True)
subprocess.run(["git", "-C", str(lib), "-c", "user.name=Fixture", "-c", "user.email=fixture",
                "commit", "-q", "--allow-empty", "-m", "seed"], check=True)
subprocess.run(["git", "-C", str(lib), "worktree", "add", "-q", "-b", "topic-lib",
                str(box / "holding/lib-topic")], check=True)
(lib / "src").mkdir()
reg = {"repos": {r: {} for r in ("anchor-a", "a-work", "anchor-b", "b-work")}, "scopes": {
    "s-owner": {"repos": ["anchor-a", "a-work"], "confidential": True},
    "s-other": {"repos": ["anchor-b", "b-work"], "confidential": True}}}
(box / "registry.json").write_text(json.dumps(reg))
for variant, entry in (("relative-glob", "b-*"), ("absolute-glob", str(root / "b-*"))):
    other = json.loads(json.dumps(reg))
    other["scopes"]["s-other"]["repos"] = ["anchor-b", entry]
    (box / (variant + ".json")).write_text(json.dumps(other))
for variant, entry in (("unregistered", "b-work"), ("unregistered-alias", "alias-b"),
                       ("unregistered-relative-glob", "b-*"),
                       ("unregistered-absolute-glob", str(root / "b-*")),
                       ("unregistered-alias-glob", "alias-*"),
                       ("unregistered-bracket-glob", "alias-?b?"),
                       ("unregistered-sub-glob", "b-work/sub*"),
                       ("unregistered-sub-absolute-glob", str(root / "b-work/sub*")),
                       ("unregistered-src-glob", "b-*/src"),
                       ("unregistered-src-absolute-glob", str(root / "b-*/src")),
                       ("absolute-literal", str(root / "b-work"))):
    other = json.loads(json.dumps(reg))
    del other["repos"]["b-work"]
    other["scopes"]["s-other"]["repos"] = ["anchor-b", entry]
    (box / (variant + ".json")).write_text(json.dumps(other))
cfg = json.loads((box / "config.json").read_text())
for variant, group in (("linked", "linked-holding"), ("explicit", str(box / "holding/b-topic")),
                       ("nested", str(box / "holding/lib-topic"))):
    cfg["projects"]["mixed"]["repos"] = ["a-work", group]
    (box / (variant + ".json")).write_text(json.dumps(cfg))
# A's anchor is also B's worktree: every spelling of B's checkout must refuse before
# touching the shared Git exclude file, including an expanded absolute glob.
box, root = setup("destination-worktree-box", ["a-work", "b-work"], [("own-a", "a-work", 2)], {})
subprocess.run(["git", "-C", str(root / "b-work"), "-c", "user.name=Fixture",
                "-c", "user.email=fixture", "commit", "-q", "--allow-empty", "-m", "seed"], check=True)
subprocess.run(["git", "-C", str(root / "b-work"), "worktree", "add", "-q", "-b", "topic-a",
                str(root / "anchor-a")], check=True)
(root / "alias-b").symlink_to(root / "b-work", target_is_directory=True)
(root / "alias-[b]").symlink_to(root / "b-work", target_is_directory=True)
(root / "b-work/sub1").mkdir()
(root / "b-work/src").mkdir()
for variant, entry in (("literal", "b-work"), ("relative-glob", "b-*"),
                       ("absolute-glob", str(root / "b-*")), ("unregistered", "b-work"),
                       ("unregistered-alias", "alias-b"),
                       ("unregistered-relative-glob", "b-*"),
                       ("unregistered-absolute-glob", str(root / "b-*")),
                       ("unregistered-alias-glob", "alias-*"),
                       ("unregistered-bracket-glob", "alias-?b?"),
                       ("unregistered-sub-glob", "b-work/sub*"),
                       ("unregistered-sub-absolute-glob", str(root / "b-work/sub*")),
                       ("unregistered-src-glob", "b-*/src"),
                       ("unregistered-src-absolute-glob", str(root / "b-*/src"))):
    reg = {"repos": {r: {} for r in ("anchor-a", "a-work", "b-work")}, "scopes": {
        "s-owner": {"repos": ["anchor-a", "a-work"], "confidential": True},
        "s-other": {"repos": [entry], "confidential": True}}}
    if variant.startswith("unregistered"):
        del reg["repos"]["b-work"]
    (box / (variant + ".json")).write_text(json.dumps(reg))
# Filename claims must retain the full path below a checkout's worktrees folder, rather than its
# primary checkout's repo_key. Test a real worktree as the report anchor.
box, root = setup("worktree-filename-box", ["base", "a-work"], [("mixed", "a-work", 2)], {})
subprocess.run(["git", "-C", str(root / "base"), "-c", "user.name=Fixture",
                "-c", "user.email=fixture", "commit", "-q", "--allow-empty", "-m", "seed"], check=True)
anchor = "base/.claude/worktrees/topic"
subprocess.run(["git", "-C", str(root / "base"), "worktree", "add", "-q", "-b", "topic",
                str(root / anchor)], check=True)
for variant, entry in (("relative", anchor + "/reports/crew/*.md"),
                       ("absolute", str(root / anchor / "reports/crew/*.md")),
                       ("unrelated", anchor + "/reports/crew/*.txt")):
    reg = {"repos": {anchor: {}, "a-work": {}}, "scopes": {
        "s-owner": {"repos": [anchor, "a-work"], "confidential": True},
        "s-other": {"repos": [entry], "confidential": True}}}
    (box / (variant + ".json")).write_text(json.dumps(reg))
# Another scope can claim only the eventual filenames, including latest.md or a resolved link.
box, root = setup("filenames-box", ["anchor-a", "a-work", "b-work"], [("mixed", "a-work", 5)], {})
(root / "alias").symlink_to(root / "anchor-a", target_is_directory=True)
for variant, entry in (("glob", "anchor-a/reports/crew/*"),
                        ("latest", "anchor-a/reports/crew/latest.*"),
                        ("linked-glob", "alias/reports/crew/*.md"), ("resolved-file", "b-work"),
                        ("unrelated", "anchor-a/reports/crew/other-*.md")):
    reg = {"repos": {"anchor-a": {}, "a-work": {}, "b-work": {}}, "scopes": {
        "s-owner": {"repos": ["anchor-a", "a-work"], "confidential": True},
        "s-other": {"repos": [entry], "confidential": True}}}
    (box / (variant + ".json")).write_text(json.dumps(reg))
# A folder the glob takes with no .git of its own, under a HOME that is itself a repo (dotfiles):
# worktree discovery must not climb to HOME and hand every open project to the scope.
box, root = setup("ceiling-box", ["anchor-a", "a-work", "team/t-app", "alpha"],
                  [("own", "a-work", 2), ("open", "alpha", 3)], {})
(root / "team/notes").mkdir()
subprocess.run(["git", "init", "-q", str(box)], check=True)
reg = {"repos": {"anchor-a": {}, "a-work": {}, "alpha": {}}, "scopes": {
    "s-owner": {"repos": ["anchor-a", "a-work"], "confidential": True},
    "s-other": {"repos": ["team/*"], "confidential": True}}}
(box / "registry.json").write_text(json.dumps(reg))
reg["scopes"]["s-other"]["repos"] = ["*-nothing"]
(box / "leading.json").write_text(json.dumps(reg))
# A relative glob names keys under the projects folder: `*cts` matches the projects folder's own
# absolute path, which must not hand it, and every open project in it, to the scope (landing review, 2026-12-13).
reg["scopes"]["s-other"]["repos"] = ["*cts"]
(box / "projects-glob.json").write_text(json.dumps(reg))
# An anchor with no .git of its own inside an open checkout: git finds the open repo above it, whose
# exclude file and working tree must never get the scope's named report (landing review, 2026-12-13).
box, root = setup("mono-box", ["mono", "secret-x"],
                  [("in-acme", "mono/acme", 6), ("sec", "secret-x", 4), ("open", "mono", 3)], {})
(root / "mono/acme").mkdir()
reg = {"repos": {"mono": {}, "mono/acme": {}, "secret-x": {}}, "scopes": {
    "s-acme": {"repos": ["mono/acme", "secret-x"], "confidential": True}}}
(box / "registry.json").write_text(json.dumps(reg))
# the same open repo registered by its absolute path: repo_key spells it relative, so a judge by key alone
# read it as unlisted (the landing review, 2026-12-15)
reg["repos"] = {str(root / "mono"): {}, "mono/acme": {}, "secret-x": {}}
(box / "absolute.json").write_text(json.dumps(reg))
# the same open repo reached through its outside worktree: git's top is the worktree, which no key names,
# while the exclude written would be mono's own (issue [crew-report-wt-top])
subprocess.run(["git", "-C", str(root / "mono"), "-c", "user.name=Fixture", "-c", "user.email=fixture",
                "commit", "-q", "--allow-empty", "-m", "seed"], check=True)
subprocess.run(["git", "-C", str(root / "mono"), "worktree", "add", "-q", "-b", "topic-wt", str(root / "mono-wt")], check=True)
(root / "mono-wt/acme").mkdir()
(box / "worktree.json").write_text(json.dumps({"repos": {"mono": {}, "mono-wt/acme": {}, "secret-x": {}}, "scopes": {
    "s-acme": {"repos": ["mono-wt/acme", "secret-x"], "confidential": True}}}))
# The core lists a scope's transcripts archive folder among its paths; an open project holding the
# archive is no scope's root for that.
box, root = setup("transcripts-box", ["anchor-a", "a-work", "transcripts"],
                  [("own", "a-work", 2), ("arch", "transcripts", 4)], {})
reg = {"repos": {"anchor-a": {}, "a-work": {}, "transcripts": {}}, "scopes": {
    "s-owner": {"repos": ["anchor-a", "a-work"], "confidential": True}}}
(box / "registry.json").write_text(json.dumps(reg))
# a second confidential scope whose registered repo is not checked out on this host
reg["repos"]["gone-repo"] = {}
reg["scopes"]["s-gone"] = {"repos": ["gone-repo"], "confidential": True}
(box / "gone.json").write_text(json.dumps(reg))
PYCROSS
outc=$(HOME="$T/ceiling-box" CLAUDE_REPOS_JSON="$T/ceiling-box/registry.json" runc "$T/ceiling-box/config.json" --week 2026-W10 --write)
has "fence, enclosing HOME repo: an open project stays named" "$(cat "$T/ceiling-box/reports/2026-W10.md" 2>&1)" "| alpha |"
nr=$(cat "$T/ceiling-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)
has "node, enclosing HOME repo: own work remains named" "$nr" "| a-work |"
lacks "node, enclosing HOME repo: an open project is no scope's" "$nr" "| alpha |"
rm_own "$T/ceiling-box/projects/anchor-a/reports"
# A glob led by a wildcard walks an open checkout it does not take in full; past the bound the
# scopes cannot be told, which withholds the node reports, and fences by text every project the glob
# could reach: `*-nothing` could take below alpha, unread (the fix-round review, 2026-12-15).
python3 -c 'import os, sys
for n in range(10001): os.makedirs(os.path.join(sys.argv[1], "d%05d" % n))' "$T/ceiling-box/projects/alpha/deps-tree"
outc=$(HOME="$T/ceiling-box" CLAUDE_REPOS_JSON="$T/ceiling-box/leading.json" runc "$T/ceiling-box/config.json" --week 2026-W10 --write)
has "fence, failed census: says the scopes cannot be told" "$outc" "confidential projects kept apart, unattributed"
shared=$(cat "$T/ceiling-box/reports/2026-W10.md" 2>&1)
lacks "fence, failed census: a project the glob could reach is never named" "$shared" "| alpha |"
lacks "fence, failed census: a confidential project is never named" "$shared" "| a-work |"
has "node, failed census: no node report, and it says so" "$outc" "no confidential scope's report written"
[ ! -e "$T/ceiling-box/projects/anchor-a/reports" ] \
  && ok "node, failed census: nothing written into the node" || bad "node, failed census: node written" "$outc"
rm_own "$T/ceiling-box/projects/alpha/deps-tree"
outg=$(HOME="$T/ceiling-box" CLAUDE_REPOS_JSON="$T/ceiling-box/projects-glob.json" runc "$T/ceiling-box/config.json" --week 2026-W10 --write)
has "fence, relative glob matching the projects folder: an open project stays named" "$(cat "$T/ceiling-box/reports/2026-W10.md" 2>&1)" "| alpha |"
has "node, relative glob matching the projects folder: the owner's node report written" "$outg" "confidential scope 1: its report written in its node"
nr=$(cat "$T/ceiling-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)
has "node, relative glob matching the projects folder: own work remains named" "$nr" "| a-work |"
lacks "node, relative glob matching the projects folder: an open project is no scope's" "$nr" "| alpha |"
rm_own "$T/ceiling-box/projects/anchor-a/reports"
outm=$(HOME="$T/mono-box" CLAUDE_REPOS_JSON="$T/mono-box/registry.json" runc "$T/mono-box/config.json" --week 2026-W10 --write)
has "node, no .git inside an open checkout: report refused" "$outm" "confidential scope 1: ignore protection could not be verified — its report not written"
[ -e "$T/mono-box/projects/mono/acme/reports" ] \
  && bad "node, no .git inside an open checkout: nothing written in the open repo's tree" "$outm" \
  || ok "node, no .git inside an open checkout: nothing written in the open repo's tree"
grep -q 'reports/crew' "$T/mono-box/projects/mono/.git/info/exclude" 2>/dev/null \
  && bad "node, no .git inside an open checkout: the open repo's exclude untouched" "$(cat "$T/mono-box/projects/mono/.git/info/exclude")" \
  || ok "node, no .git inside an open checkout: the open repo's exclude untouched"
# An open repo registered by its absolute path is as registered as by its key: the anchor inside it is refused.
outm=$(HOME="$T/mono-box" CLAUDE_REPOS_JSON="$T/mono-box/absolute.json" runc "$T/mono-box/config.json" --week 2026-W10 --write)
has "node, no .git inside an open checkout registered by absolute path: report refused" "$outm" "confidential scope 1: ignore protection could not be verified — its report not written"
[ -e "$T/mono-box/projects/mono/acme/reports" ] \
  && bad "node, open checkout registered by absolute path: nothing written in the open repo's tree" "$outm" \
  || ok "node, open checkout registered by absolute path: nothing written in the open repo's tree"
grep -q 'reports/crew' "$T/mono-box/projects/mono/.git/info/exclude" 2>/dev/null \
  && bad "node, open checkout registered by absolute path: the open repo's exclude untouched" "$(cat "$T/mono-box/projects/mono/.git/info/exclude")" \
  || ok "node, open checkout registered by absolute path: the open repo's exclude untouched"
rm_own "$T/mono-box/projects/mono/acme/reports"
# An anchor in an open repo's outside worktree is refused too: its exclude is the open repo's.
outm=$(HOME="$T/mono-box" CLAUDE_REPOS_JSON="$T/mono-box/worktree.json" runc "$T/mono-box/config.json" --week 2026-W10 --write)
has "node, anchor in an open repo's outside worktree: report refused" "$outm" "confidential scope 1: ignore protection could not be verified — its report not written"
[ -e "$T/mono-box/projects/mono-wt/acme/reports" ] \
  && bad "node, anchor in an open repo's outside worktree: nothing written in the worktree" "$outm" \
  || ok "node, anchor in an open repo's outside worktree: nothing written in the worktree"
grep -q 'reports/crew' "$T/mono-box/projects/mono/.git/info/exclude" 2>/dev/null \
  && bad "node, anchor in an open repo's outside worktree: the open repo's exclude untouched" "$(cat "$T/mono-box/projects/mono/.git/info/exclude")" \
  || ok "node, anchor in an open repo's outside worktree: the open repo's exclude untouched"
rm_own "$T/mono-box/projects/mono-wt/acme/reports"
# A registered repo of another scope not checked out here fails no census: each scope keeps its row and node.
outg=$(HOME="$T/transcripts-box" CLAUDE_REPOS_JSON="$T/transcripts-box/gone.json" runc "$T/transcripts-box/config.json" --week 2026-W10 --write)
lacks "fence, a scope's repo not on this host: the census reads whole" "$outg" "scope ownership cannot be read"
has "fence, a scope's repo not on this host: the other scope keeps its row" "$(cat "$T/transcripts-box/reports/2026-W10.md" 2>&1)" "| (confidential #1) | 2 · 2 min |"
has "node, a scope's repo not on this host: the other scope's report is written" "$outg" "confidential scope 1: its report written in its node"
has "node, a scope's repo not on this host: own work remains named" "$(cat "$T/transcripts-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)" "| a-work |"
rm_own "$T/transcripts-box/projects/anchor-a/reports"
outt=$(HOME="$T/transcripts-box" CLAUDE_REPOS_JSON="$T/transcripts-box/registry.json" runc "$T/transcripts-box/config.json" --week 2026-W10 --write)
has "fence, transcripts archive: the open project stays named" "$(cat "$T/transcripts-box/reports/2026-W10.md" 2>&1)" "| transcripts |"
nr=$(cat "$T/transcripts-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)
has "node, transcripts archive: own work remains named" "$nr" "| a-work |"
lacks "node, transcripts archive: the open project is no scope's" "$nr" "| transcripts |"
for variant in unregistered registered absolute destination linked linked-parent linked-absolute linked-glob linked-absolute-glob linked-destination linked-destination-glob; do
  outp=$(HOME="$T/parent-box" CLAUDE_REPOS_JSON="$T/parent-box/$variant.json" runc "$T/parent-box/config.json" --week 2026-W10 --write)
  has "node, $variant parent: shared destination refused" "$outp" "confidential scope 1: its reports folder resolves outside its node — refused"
  [ -e "$T/parent-box/projects/team/anchor/reports/crew/2026-W10.md" ] \
    && bad "node, $variant parent: no named report written" "$outp" || ok "node, $variant parent: no named report written"
  rm_own "$T/parent-box/projects/team/anchor/reports"
done
for variant in linked-unrelated linked-unrelated-glob; do
  outp=$(HOME="$T/parent-box" CLAUDE_REPOS_JSON="$T/parent-box/$variant.json" runc "$T/parent-box/config.json" --week 2026-W10 --write)
  has "node, $variant: an unrelated entry permits the node report" "$outp" "confidential scope 1: its report written in its node"
  has "node, $variant: own work remains named" "$(cat "$T/parent-box/projects/team/anchor/reports/crew/2026-W10.md" 2>&1)" "| private-work |"
  rm_own "$T/parent-box/projects/team/anchor/reports"
done
for registry in registry relative-glob absolute-glob unregistered unregistered-alias absolute-literal unregistered-relative-glob unregistered-absolute-glob unregistered-sub-glob unregistered-sub-absolute-glob unregistered-src-glob unregistered-src-absolute-glob; do
  for variant in config linked explicit; do
    outwt=$(HOME="$T/worktree-box" CLAUDE_REPOS_JSON="$T/worktree-box/$registry.json" runc "$T/worktree-box/$variant.json" --week 2026-W10 --write)
    for side in a b; do
      nr=$(cat "$T/worktree-box/projects/anchor-$side/reports/crew/2026-W10.md" 2>&1)
      has "node, $registry $variant worktree group: $side's own work remains named" "$nr" "| $side-work |"
      lacks "node, $registry $variant worktree group: mixed project excluded from $side" "$nr" "| mixed |"
      lacks "node, $registry $variant worktree group: mixed opening excluded from $side" "$nr" "/group-open"
      rm_own "$T/worktree-box/projects/anchor-$side/reports"
    done
  done
done
# A glob that takes a link (`alias-*` takes alias-b, `alias-?b?` alias-[b], both links to b-work) never follows
# it: the link and what it leads to (b-work and its worktrees, read by git alone) are suspects, so b-work and
# a group holding its worktree are each their own unattributed row, and the rest of the census stands
# (the fix-round review, 2026-12-15).
for registry in unregistered-alias-glob unregistered-bracket-glob; do
  for variant in config linked explicit; do
    outwt=$(HOME="$T/worktree-box" CLAUDE_REPOS_JSON="$T/worktree-box/$registry.json" runc "$T/worktree-box/$variant.json" --week 2026-W10 --write)
    lacks "fence, $registry $variant: a link the glob takes fails no census" "$outwt" "scope ownership cannot be read"
    shared=$(cat "$T/worktree-box/reports/2026-W10.md" 2>&1)
    lacks "fence, $registry $variant: the link's target is never named" "$shared" "| b-work |"
    lacks "fence, $registry $variant: the shared report never names the mixed project" "$shared" "| mixed |"
    nr=$(cat "$T/worktree-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)
    has "node, $registry $variant: a's own work remains named" "$nr" "| a-work |"
    lacks "node, $registry $variant: mixed project excluded from a" "$nr" "| mixed |"
    lacks "node, $registry $variant: mixed opening excluded from a" "$nr" "/group-open"
    lacks "node, $registry $variant: mixed project excluded from b" "$(cat "$T/worktree-box/projects/anchor-b/reports/crew/2026-W10.md" 2>&1)" "| mixed |"
    rm_own "$T/worktree-box/projects/anchor-a/reports" "$T/worktree-box/projects/anchor-b/reports"
  done
done
# a folder the glob takes inside a checkout nested below an earlier match keeps that checkout's worktrees
for registry in unregistered-src-glob unregistered-src-absolute-glob; do
  outwt=$(HOME="$T/worktree-box" CLAUDE_REPOS_JSON="$T/worktree-box/$registry.json" runc "$T/worktree-box/nested.json" --week 2026-W10 --write)
  nr=$(cat "$T/worktree-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)
  has "node, $registry nested checkout: A's own work remains named" "$nr" "| a-work |"
  lacks "node, $registry nested checkout: mixed project excluded from a" "$nr" "| mixed |"
  lacks "node, $registry nested checkout: mixed opening excluded from a" "$nr" "/group-open"
  rm_own "$T/worktree-box/projects/anchor-a/reports" "$T/worktree-box/projects/anchor-b/reports"
done
dest_box="$T/destination-worktree-box"
cp "$dest_box/projects/b-work/.git/info/exclude" "$dest_box/exclude-before"
for registry in literal relative-glob absolute-glob unregistered unregistered-alias unregistered-relative-glob unregistered-absolute-glob unregistered-alias-glob unregistered-bracket-glob unregistered-sub-glob unregistered-sub-absolute-glob unregistered-src-glob unregistered-src-absolute-glob; do
  outwt=$(HOME="$dest_box" CLAUDE_REPOS_JSON="$dest_box/$registry.json" runc "$dest_box/config.json" --week 2026-W10 --write)
  has "node, $registry destination worktree: shared anchor refused" "$outwt" "confidential scope 1: its reports folder resolves outside its node — refused"
  cmp -s "$dest_box/exclude-before" "$dest_box/projects/b-work/.git/info/exclude" \
    && ok "node, $registry destination worktree: ignore file untouched" || bad "node, $registry destination worktree: ignore file changed" "$outwt"
  [ ! -e "$dest_box/projects/anchor-a/reports" ] \
    && ok "node, $registry destination worktree: no named report folder" || bad "node, $registry destination worktree: report folder written" "$outwt"
  rm_own "$dest_box/projects/anchor-a/reports"
  cp "$dest_box/exclude-before" "$dest_box/projects/b-work/.git/info/exclude"
done
# A link back to b-work (`b-*/src` walks b-work, which it does not take, and could take below the link)
# and a link that loops on itself are never followed; both lie in b-work, which the census reads through
# b-work/src, so they leave nothing unread and the census stands (the fix-round review, 2026-12-15).
for link in cycle self; do
  if [ "$link" = cycle ]; then ln -s "$T/worktree-box/projects/b-work" "$T/worktree-box/projects/b-work/cycle"; else ln -s self "$T/worktree-box/projects/b-work/self"; fi
  outwt=$(HOME="$T/worktree-box" CLAUDE_REPOS_JSON="$T/worktree-box/unregistered-src-glob.json" runc "$T/worktree-box/config.json" --week 2026-W10 --write)
  lacks "fence, glob $link link: the census stands" "$outwt" "scope ownership cannot be read"
  shared=$(cat "$T/worktree-box/reports/2026-W10.md" 2>&1)
  lacks "fence, glob $link link: b-work never named" "$shared" "| b-work |"
  lacks "fence, glob $link link: no mixed row name" "$shared" "| mixed |"
  lacks "fence, glob $link link: no mixed opening name" "$shared" "/group-open"
  nr=$(cat "$T/worktree-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)
  has "node, glob $link link: own work remains named" "$nr" "| a-work |"
  lacks "node, glob $link link: mixed project excluded" "$nr" "| mixed |"
  rm_own "$T/worktree-box/projects/anchor-a/reports" "$T/worktree-box/projects/anchor-b/reports" "$T/worktree-box/projects/b-work/$link"
done
# A checkout's `.env` linked to a shared file (the layout the overlay prescribes) is a suspect, never a census
# failure: b-work stays its scope's (the fix-round review's boxA, 2026-12-15).
printf 'X=1\n' > "$T/shared.env"
ln -s "$T/shared.env" "$T/worktree-box/projects/b-work/.env"
outwt=$(HOME="$T/worktree-box" CLAUDE_REPOS_JSON="$T/worktree-box/unregistered-src-glob.json" runc "$T/worktree-box/config.json" --week 2026-W10 --write)
lacks "fence, a .env link the glob could take: the census stands" "$outwt" "scope ownership cannot be read"
shared=$(cat "$T/worktree-box/reports/2026-W10.md" 2>&1)
lacks "fence, a .env link the glob could take: b-work never named" "$shared" "| b-work |"
has "fence, a .env link the glob could take: b-work's time is a confidential row" "$shared" "| (confidential #"
has "node, a .env link the glob could take: b-work in its scope's node" "$(cat "$T/worktree-box/projects/anchor-b/reports/crew/2026-W10.md" 2>&1)" "| b-work |"
rm_own "$T/worktree-box/projects/anchor-a/reports" "$T/worktree-box/projects/anchor-b/reports" "$T/worktree-box/projects/b-work/.env"
# A matched checkout's own tree is never walked, so its size never exhausts the bound (a JS checkout's
# node_modules) and a link or loop in it is never met.
python3 -c 'import os, sys
for n in range(10001): os.makedirs(os.path.join(sys.argv[1], "d%05d" % n))' "$T/worktree-box/projects/b-work/deps-tree"
ln -s "$T/worktree-box/projects/b-work" "$T/worktree-box/projects/b-work/cycle"
outwt=$(HOME="$T/worktree-box" CLAUDE_REPOS_JSON="$T/worktree-box/unregistered-relative-glob.json" runc "$T/worktree-box/config.json" --week 2026-W10 --write)
lacks "fence, unregistered-relative-glob census: a matched checkout's tree anonymizes nothing" "$outwt" "scope ownership cannot be read"
nr=$(cat "$T/worktree-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)
has "node, unregistered-relative-glob census: own work remains named" "$nr" "| a-work |"
lacks "node, unregistered-relative-glob census: mixed project excluded" "$nr" "| mixed |"
rm_own "$T/worktree-box/projects/anchor-a/reports" "$T/worktree-box/projects/anchor-b/reports"
rm_own "$T/worktree-box/projects/b-work/cycle" "$T/worktree-box/projects/b-work/self" "$T/worktree-box/projects/b-work/deps-tree"
# A checkout git cannot list fails the census: its outside worktree unread, a project holding it
# would read as the other scope's alone and enter that scope's node report.
mkdir -p "$T/gitfail-bin"
printf '%s\n' '#!/bin/sh' 'case "$1 $3 $4" in "-C worktree list") case "$2" in */b-work) exit 128;; esac;; esac' \
  "exec \"$(command -v git)\" \"\$@\"" > "$T/gitfail-bin/git"
chmod +x "$T/gitfail-bin/git"
outgf=$(PATH="$T/gitfail-bin:$PATH" HOME="$T/worktree-box" CLAUDE_REPOS_JSON="$T/worktree-box/registry.json" runc "$T/worktree-box/explicit.json" --week 2026-W10 --write)
has "fence, git cannot list a checkout: the census says so" "$outgf" "scope ownership cannot be read"
for side in a b; do
  [ ! -e "$T/worktree-box/projects/anchor-$side/reports" ] \
    && ok "node, git cannot list a checkout: no named report for $side" || bad "node, git cannot list a checkout: report written for $side" "$outgf"
  rm_own "$T/worktree-box/projects/anchor-$side/reports"
done
# So does a matched folder with no .git of its own that git refuses (dubious ownership), not only a
# checkout: b-work's outside worktree unread, mixed would read as s-owner's alone (landing review 3).
printf '%s\n' '#!/bin/sh' 'case "$1 $3 $4" in "-C worktree list") case "$2" in */b-work/sub1) echo "fatal: detected dubious ownership in repository" >&2; exit 128;; esac;; esac' \
  "exec \"$(command -v git)\" \"\$@\"" > "$T/gitfail-bin/git"
outgf=$(PATH="$T/gitfail-bin:$PATH" HOME="$T/worktree-box" CLAUDE_REPOS_JSON="$T/worktree-box/unregistered-sub-glob.json" runc "$T/worktree-box/explicit.json" --week 2026-W10 --write)
has "fence, git refuses a matched plain folder: the census says so" "$outgf" "scope ownership cannot be read"
lacks "fence, git refuses a matched plain folder: b-work, which the glob could reach, is never named" "$(cat "$T/worktree-box/reports/2026-W10.md" 2>&1)" "| b-work |"
for side in a b; do
  [ ! -e "$T/worktree-box/projects/anchor-$side/reports" ] \
    && ok "node, git refuses a matched plain folder: no named report for $side" || bad "node, git refuses a matched plain folder: report written for $side" "$outgf"
  rm_own "$T/worktree-box/projects/anchor-$side/reports"
done
# A .git file whose folder is gone names no worktrees, in the words of git before 2.56 and in 2.56's; any other error,
# and the new words not at its start, leave the census unread.
cat > "$T/worded.py" <<'PYW'
import importlib.machinery, importlib.util, os, sys
ld = importlib.machinery.SourceFileLoader("crew_report", os.environ["CR_TOOL"])
spec = importlib.util.spec_from_loader("crew_report", ld); cr = importlib.util.module_from_spec(spec); ld.exec_module(cr)
top = sys.argv[1]
for read in (cr.bounded_worktrees, cr.suspect_trees):
    try:
        print("alone" if [str(t) for t in read(top)] == [top] else "more")
    except OSError as ex:
        print(ex)
PYW
worded() {   # what each reader makes of a git that answers `worktree list` with "fatal: $1"
  printf '#!/bin/sh\necho "fatal: %s" >&2\nexit 128\n' "$1" > "$T/gitfail-bin/git"
  CR_TOOL="$D/bin/crew-report" PATH="$T/gitfail-bin:$PATH" python3 "$T/worded.py" "$T/gitfail-bin" 2>&1 | tr '\n' ','
}
for said in "not a git repository: /x/.git/worktrees/wt" "gitfile does not point to a valid repository: /x/wt/.git"; do
  got=$(worded "$said")
  [ "$got" = "alone,alone," ] && ok "worktrees: no repository there, said as '${said%%:*}'" || bad "worktrees: '${said%%:*}'" "$got"
done
for said in "invalid gitfile format: /x/wt/.git" "cannot read '/x/gitfile does not point to a valid repository: '"; do
  got=$(worded "$said")
  [ "$got" = "worktree list unread,worktree list unread," ] && ok "worktrees: unread on '${said%%:*}'" || bad "worktrees: unread on '${said%%:*}'" "$got"
done
# Membership edges (landing review 3): a glob taking the projects folder itself (`*.*` matches its
# relpath "."), an empty or "." entry, and a registered plain folder under a HOME that is a repo
# (the core's unbounded discovery hands HOME to the scope) must not make an open project the scope's.
cat > "$T/edge-scopes.py" <<'PYE'
import importlib.machinery, importlib.util, json, os, sys
ld = importlib.machinery.SourceFileLoader("crew_report", os.environ["CR_TOOL"])
spec = importlib.util.spec_from_loader("crew_report", ld); cr = importlib.util.module_from_spec(spec); ld.exec_module(cr)
reg = json.load(open(os.environ["CLAUDE_REPOS_JSON"]))
root = os.path.join(os.environ["HOME"], "projects")
c = {"projects_root": root, "projects": {}}
census = {}
got = cr.fence_scopes(c, os.environ.get("EDGE_PROJECTS", "open-a beta acme.io").split(), snap=(reg, False), census=census)
print("census failed" if census.get("failed") else "census whole")
for p, s in sorted(got.items()):
    print("%s -> %s" % (p, "quoted" if s is None else ",".join(sorted(s))))
PYE
edge() {  # box registry-json [projects] — fence_scopes over the projects (default open-a, beta and acme.io)
  box="$T/edge-$1"
  [ -d "$box/projects" ] || { mkdir -p "$box/projects" && for r in open-a anchor-b beta acme acme.io; do git init -q "$box/projects/$r"; done; mkdir -p "$box/projects/notes"; }
  printf '%s\n' "$2" > "$box/registry.json"
  EDGE_PROJECTS="${3:-open-a beta acme.io}" HOME="$box" CLAUDE_REPOS_JSON="$box/registry.json" CR_TOOL="$D/bin/crew-report" python3 "$T/edge-scopes.py" 2>&1
}
two='"s-two": {"repos": ["anchor-b", "beta"], "confidential": true}'
regs='"repos": {"open-a": {}, "anchor-b": {}, "beta": {}, "acme": {}, "acme.io": {}, "notes": {}}'
oute=$(edge dot "{$regs, \"scopes\": {\"s-dot\": {\"repos\": [\"*.*\"], \"confidential\": true}, $two}}")
has "fence, a glob taking the projects folder: the open project stays quoted" "$oute" "open-a -> quoted"
has "fence, a glob taking the projects folder: another scope keeps its own" "$oute" "beta -> s-two"
has "fence, a glob taking the projects folder: its own match is its" "$oute" "acme.io -> s-dot"
for e in '""' '"."'; do
  oute=$(edge "entry${#e}" "{$regs, \"scopes\": {\"s-one\": {\"repos\": [\"acme\", $e], \"confidential\": true}, $two}}")
  has "fence, entry $e: names no folder, the open project stays quoted" "$oute" "open-a -> quoted"
  has "fence, entry $e: another scope keeps its own" "$oute" "beta -> s-two"
done
git init -q "$T/edge-homerepo"
oute=$(edge homerepo "{$regs, \"scopes\": {\"s-one\": {\"repos\": [\"acme\", \"notes\"], \"confidential\": true}, $two}}")
has "fence, plain folder under a HOME repo: the census reads whole" "$oute" "census whole"
lacks "fence, plain folder under a HOME repo: the open project is not the scope's" "$oute" "open-a -> s-one"
has "fence, plain folder under a HOME repo: another scope keeps its own" "$oute" "beta -> s-two"
# An open umbrella scope listed before a confidential glob scope hides nothing: each confidential scope
# is asked alone, so the glob's project, not on disk (a deleted checkout whose sessions are archived),
# still folds into its scope (the landing review, 2026-12-15).
oute=$(edge umbrella '{"repos": {"open-a": {}}, "scopes": {"s-all": {"repos": ["*"]}, "s-glob": {"repos": ["client-*"], "confidential": true}}}' "open-a client-x")
has "fence, an open umbrella listed first: the glob's project is still its scope's" "$oute" "client-x -> s-glob"
has "fence, an open umbrella listed first: the open project stays quoted" "$oute" "open-a -> quoted"
# A folder named as the entry is (`client-[x]`, which fnmatch reads as a class) is the entry's, as entry_takes
# says: its outside worktree's project folds into the scope (the fix-round review's boxL, 2026-12-15).
lit="$T/edge-lit/projects"
mkdir -p "$lit" && git init -q "$lit/anchor-b" && git init -q "$lit/client-[x]"
git -C "$lit/client-[x]" -c user.name=Fixture -c user.email=fixture commit -q --allow-empty -m seed
git -C "$lit/client-[x]" worktree add -q -b topic-x "$lit/wt-holder/wt"
oute=$(edge lit '{"repos": {"anchor-b": {}}, "scopes": {"s-lit": {"repos": ["anchor-b", "client-[x]"], "confidential": true}}}' "wt-holder/wt")
has "fence, a folder named as a bracket entry: its worktree's project is the scope's" "$oute" "wt-holder/wt -> s-lit"
# The census prunes a child by name before reading anything about it: a link the glob cannot take (here into
# a folder no one may enter, standing for a hung mount) is never stat'ed, so it neither hangs nor fails it.
mkdir -p "$T/locked-box/inner" && chmod 000 "$T/locked-box"
ln -s "$T/locked-box/inner/mount" "$T/worktree-box/projects/mnt-link"
cat > "$T/census-reads.py" <<'PYR'
import importlib.machinery, importlib.util, os
ld = importlib.machinery.SourceFileLoader("crew_report", os.environ["CR_TOOL"])
spec = importlib.util.spec_from_loader("crew_report", ld); cr = importlib.util.module_from_spec(spec); ld.exec_module(cr)
seen, real = [], os.scandir
class Entry:   # a DirEntry noting each read of the entry itself
    def __init__(self, e):
        self._e, self.name, self.path = e, e.name, e.path
    def __getattr__(self, what):
        seen.append((self.name, what))
        return getattr(self._e, what)
class Listing:
    def __init__(self, it):
        self._it = it
    def __enter__(self):
        return self
    def __exit__(self, *a):
        self._it.close()
    def __iter__(self):
        return (Entry(e) for e in self._it)
class Scandir:   # an object, not a function: pathlib may bind a plain one as a method (regatta's Traps)
    def __call__(self, path="."):
        return Listing(real(path))
os.scandir = Scandir()
try:
    found = cr.scope_glob_checkouts({"repos": ["b-*"], "confidential": True}, [])
finally:
    os.scandir = real
print("b-work found" if any(f.endswith("/b-work") for f in found) else "b-work missing")
print("mnt-link read: " + (",".join(w for n, w in seen if n == "mnt-link") or "never"))
PYR
outr=$(HOME="$T/worktree-box" CR_TOOL="$D/bin/crew-report" python3 "$T/census-reads.py" 2>&1)
has "census, a link the glob cannot take: the glob's own checkout is found" "$outr" "b-work found"
has "census, a link the glob cannot take: never read" "$outr" "mnt-link read: never"
outwt=$(HOME="$T/worktree-box" CLAUDE_REPOS_JSON="$T/worktree-box/unregistered-relative-glob.json" runc "$T/worktree-box/config.json" --week 2026-W10 --write)
lacks "fence, a link the glob cannot take into a closed folder: the census reads whole" "$outwt" "scope ownership cannot be read"
has "node, a link the glob cannot take into a closed folder: the node report is written" "$(cat "$T/worktree-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)" "| a-work |"
rm_own "$T/worktree-box/projects/anchor-a/reports" "$T/worktree-box/projects/anchor-b/reports"
chmod 755 "$T/locked-box"; rm_own "$T/worktree-box/projects/mnt-link"
# A census that fails in the week's read fails the nodes too: a second census reading whole would
# write a week with rows into a node as an idle one.
cat > "$T/census-once.py" <<'PYC'
import importlib.machinery, importlib.util, os
ld = importlib.machinery.SourceFileLoader("crew_report", os.environ["CR_TOOL"])
spec = importlib.util.spec_from_loader("crew_report", ld); cr = importlib.util.module_from_spec(spec); ld.exec_module(cr)
calls, orig = [0], cr.scope_glob_checkouts
def once(sc, suspects):
    calls[0] += 1
    if calls[0] == 1:
        raise FileNotFoundError("removed mid-walk")
    return orig(sc, suspects)
cr.scope_glob_checkouts = once
cr.main(["week", "--week", "2026-W10", "--write"])
PYC
mkdir -p "$T/worktree-box/projects/anchor-a/reports/crew"
outce=$(HOME="$T/worktree-box" CLAUDE_REPOS_JSON="$T/worktree-box/unregistered-relative-glob.json" CREW_REPORT_CONFIG="$T/worktree-box/config.json" CREW_REPORT_AFINFO="$T/afinfo" CR_TOOL="$D/bin/crew-report" python3 "$T/census-once.py" 2>&1)
has "node, census failed once: no node report and says so" "$outce" "scope ownership cannot be read — no confidential scope's report written"
[ ! -e "$T/worktree-box/projects/anchor-a/reports/crew/2026-W10.md" ] \
  && ok "node, census failed once: a node keeping its reports gets no idle week" || bad "node, census failed once: idle week written" "$outce"
rm_own "$T/worktree-box/projects/anchor-a/reports"
wt_box="$T/worktree-filename-box"
wt_anchor="$wt_box/projects/base/.claude/worktrees/topic"
cp "$wt_box/projects/base/.git/info/exclude" "$wt_box/exclude-before"
for registry in relative absolute; do
  outwt=$(HOME="$wt_box" CLAUDE_REPOS_JSON="$wt_box/$registry.json" runc "$wt_box/config.json" --week 2026-W10 --write)
  has "node, $registry worktree filename: destination refused" "$outwt" "confidential scope 1: its reports folder resolves outside its node — refused"
  cmp -s "$wt_box/exclude-before" "$wt_box/projects/base/.git/info/exclude" \
    && ok "node, $registry worktree filename: ignore file untouched" || bad "node, $registry worktree filename: ignore file changed" "$outwt"
  [ ! -e "$wt_anchor/reports" ] \
    && ok "node, $registry worktree filename: no named report folder" || bad "node, $registry worktree filename: report folder written" "$outwt"
  rm_own "$wt_anchor/reports"
  cp "$wt_box/exclude-before" "$wt_box/projects/base/.git/info/exclude"
done
outwt=$(HOME="$wt_box" CLAUDE_REPOS_JSON="$wt_box/unrelated.json" runc "$wt_box/config.json" --week 2026-W10 --write)
has "node, unrelated worktree filename: report written" "$outwt" "confidential scope 1: its report written in its node"
nr=$(cat "$wt_anchor/reports/crew/2026-W10.md" 2>&1)
has "node, unrelated worktree filename: own rows stay named" "$nr" "| a-work |"
has "node, unrelated worktree filename: own opening stays named" "$nr" "/group-open"
cat > "$T/node-files.py" <<'PYFILES'
import importlib.machinery, importlib.util, os
ld = importlib.machinery.SourceFileLoader("crew_report", os.environ["CR_TOOL"])
cr = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(cr)
cr.last_complete_week = lambda tz: "2026-W10"
cr.main(["week", "--week", "2026-W10", "--write"])
PYFILES
file_node="$T/filenames-box/projects/anchor-a"
cp "$file_node/.git/info/exclude" "$T/file-exclude-before"
for variant in glob latest linked-glob resolved-file; do
  if [ "$variant" = resolved-file ]; then
    mkdir -p "$file_node/reports/crew"
    ln -s "$T/filenames-box/projects/b-work/private.md" "$file_node/reports/crew/2026-W10.md"
  fi
  outf=$(HOME="$T/filenames-box" CLAUDE_REPOS_JSON="$T/filenames-box/$variant.json" CREW_REPORT_CONFIG="$T/filenames-box/config.json" CR_TOOL="$D/bin/crew-report" python3 "$T/node-files.py" 2>&1)
  has "node, $variant filenames: shared destination refused" "$outf" "confidential scope 1: its reports folder resolves outside its node — refused"
  cmp -s "$file_node/.git/info/exclude" "$T/file-exclude-before" \
    && ok "node, $variant filenames: ignore file untouched" || bad "node, $variant filenames: ignore file changed" "$outf"
  [ ! -f "$file_node/reports/crew/2026-W10.md" ] && [ ! -e "$file_node/reports/crew/latest.md" ] \
    && ok "node, $variant filenames: no named report written" || bad "node, $variant filenames: named report written" "$outf"
  if [ "$variant" = resolved-file ]; then
    [ -L "$file_node/reports/crew/2026-W10.md" ] && ok "node, resolved filename: link untouched" || bad "node, resolved filename: link replaced" "$outf"
  fi
  rm_own "$file_node/reports"
  cp "$T/file-exclude-before" "$file_node/.git/info/exclude"
done
outf=$(HOME="$T/filenames-box" CLAUDE_REPOS_JSON="$T/filenames-box/unrelated.json" CREW_REPORT_CONFIG="$T/filenames-box/config.json" CR_TOOL="$D/bin/crew-report" python3 "$T/node-files.py" 2>&1)
has "node, unrelated filename glob: the report is written" "$outf" "confidential scope 1: its report written in its node"
has "node, unrelated filename glob: own rows stay named" "$(cat "$file_node/reports/crew/2026-W10.md" 2>&1)" "| a-work |"
[ -f "$file_node/reports/crew/latest.md" ] && ok "node, unrelated filename glob: latest written too" || bad "node, unrelated filename glob: latest missing" "$outf"
rm_own "$file_node/reports"
for registry in registry unregistered linked absolute glob glob-linked glob-absolute glob-class glob-question; do
  for variant in config resolved; do
    outm=$(HOME="$T/group-box" CLAUDE_REPOS_JSON="$T/group-box/$registry.json" runc "$T/group-box/$variant.json" --week 2026-W10 --write)
    nr=$(cat "$T/group-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)
    shared=$(cat "$T/group-box/reports/2026-W10.md" 2>&1)
    has "node, $registry $variant group: own work remains named" "$nr" "| a-work | 2 · 2 min |"
    lacks "node, $registry $variant group: mixed project excluded" "$nr" "| mixed |"
    lacks "node, $registry $variant group: mixed opening excluded" "$nr" "/group-open"
    has "fence, $registry $variant group: mixed project keeps its own confidential row" "$shared" "| (confidential #1) | 2 · 5 min |"
    lacks "fence, $registry $variant group: shared report never names the mixed project" "$shared" "| mixed |"
    rm_own "$T/group-box/projects/anchor-a/reports"
  done
done
HOME="$T/group-box" CLAUDE_REPOS_JSON="$T/group-box/single.json" runc "$T/group-box/config.json" --week 2026-W10 --write > /dev/null
has "node, linked group in one scope: mixed project remains named" "$(cat "$T/group-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)" "| mixed | 2 · 5 min |"
has "node, linked group in one scope: its opening remains named" "$(cat "$T/group-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)" "/group-open 1"
for registry in glob-unrelated glob-neighbor; do
  rm_own "$T/group-box/projects/anchor-a/reports"
  HOME="$T/group-box" CLAUDE_REPOS_JSON="$T/group-box/$registry.json" runc "$T/group-box/config.json" --week 2026-W10 --write > /dev/null
  nr=$(cat "$T/group-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)
  has "node, $registry: the mixed project remains named" "$nr" "| mixed | 2 · 5 min |"
  has "node, $registry: its opening remains named" "$nr" "/group-open 1"
done
# A leading wildcard could take below every child of the projects folder, the link linked-group among them:
# never followed, it and its target (team) are suspects, so mixed, which lists it, is its own unattributed
# row, and the census stands (the fix-round review, 2026-12-15).
rm_own "$T/group-box/projects/anchor-a/reports"
outl=$(HOME="$T/group-box" CLAUDE_REPOS_JSON="$T/group-box/glob-leading.json" runc "$T/group-box/config.json" --week 2026-W10 --write)
lacks "fence, glob-leading: a link the glob could take fails no census" "$outl" "scope ownership cannot be read"
shared=$(cat "$T/group-box/reports/2026-W10.md" 2>&1)
lacks "fence, glob-leading: the shared report never names the mixed project" "$shared" "| mixed |"
lacks "fence, glob-leading: nor b-work" "$shared" "| b-work |"
nr=$(cat "$T/group-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)
has "node, glob-leading: own work remains named" "$nr" "| a-work |"
lacks "node, glob-leading: mixed, near the link, in no node" "$nr" "| mixed |"
rm_own "$T/group-box/projects/anchor-a/reports"
for variant in lexical resolved nested; do
  outa=$(HOME="$T/alias-box" CLAUDE_REPOS_JSON="$T/alias-box/registry.json" runc "$T/alias-box/$variant.json" --week 2026-W10 --write)
  nr=$(cat "$T/alias-box/projects/anchor-a/reports/crew/2026-W10.md" 2>&1)
  shared=$(cat "$T/alias-box/reports/2026-W10.md" 2>&1)
  has "node, $variant alias: own work remains named" "$nr" "| a-work | 2 · 2 min |"
  lacks "node, $variant alias: mixed project excluded" "$nr" "| mixed |"
  lacks "node, $variant alias: mixed opening excluded" "$nr" "/group-open"
  has "fence, $variant alias: mixed project keeps its own confidential row" "$shared" "| (confidential #1) | 2 · 5 min |"
  rm_own "$T/alias-box/projects/anchor-a/reports"
done
outbr=$(HOME="$T/bracket-box" CLAUDE_REPOS_JSON="$T/bracket-box/registry.json" runc "$T/bracket-box/config.json" --week 2026-W10 --write)
brnode="$T/bracket-box/projects/outer/team[1]/anchor/reports/crew/2026-W10.md"
has "node, bracket anchor: report written with verified ignore" "$outbr" "confidential scope 1: its report written in its node"
[ -f "$brnode" ] && ok "node, bracket anchor: named report exists" || bad "node, bracket anchor: named report missing" "$outbr"
git -C "$T/bracket-box/projects/outer" check-ignore -q -- "$brnode" \
  && ok "node, bracket anchor: Git ignores the literal report path" || bad "node, bracket anchor: report is not ignored" "$outbr"
rm_own "$T/bracket-box/projects/outer/team[1]/anchor/reports"
printf '!team*/anchor/reports/\n!team*/anchor/reports/crew/\n!team*/anchor/reports/crew/*.md\n' > "$T/bracket-box/projects/outer/.gitignore"
outbr=$(HOME="$T/bracket-box" CLAUDE_REPOS_JSON="$T/bracket-box/registry.json" runc "$T/bracket-box/config.json" --week 2026-W10 --write)
has "node, exclude overridden: unprotected report refused" "$outbr" "confidential scope 1: ignore protection could not be verified — its report not written"
[ -e "$brnode" ] && bad "node, exclude overridden: no named report written" "$outbr" || ok "node, exclude overridden: no named report written"

# an idle configured confidential repo (0 docs, no row) does not fold onto a sibling row's docs
mkdir -p "$T/idle-box/projects/zeta-vault" "$T/idle-box/projects/grp/inner/.git" "$T/idle-box/.claude/projects/-grp"
git init -q "$T/idle-box/projects/zeta-vault"
python3 - "$T/idle-box" <<'PYI'
import json, sys
box = sys.argv[1]
def ev(n, ts):
    return {"type": "user", "uuid": "i%02d" % n, "sessionId": "iz1", "timestamp": ts,
            "cwd": box + "/projects/grp", "entrypoint": "claude-vscode",
            "origin": {"kind": "human"}, "message": {"role": "user", "content": "note"}}
with open(box + "/.claude/projects/-grp/g.jsonl", "w") as f:
    for n, ts in ((1, "2026-03-03T15:00:00Z"), (2, "2026-03-03T15:04:00Z")):
        f.write(json.dumps(ev(n, ts)) + "\n")
PYI
printf '{"repos": {"zeta-vault": {}, "grp/inner": {}}, "scopes": {"s-idle": {"repos": ["zeta-vault", "grp/inner"], "confidential": true}}}\n' > "$T/idle-r.json"
printf '{"projects_root": "%s/projects", "reports": "%s/idle-reports", "chrome": "%s/no-such-chrome", "projects": {"zeta-vault": {"terms": ["quartz"]}}}\n' "$T/idle-box" "$T" "$T" > "$T/idle-c.json"
HOME="$T/idle-box" CLAUDE_REPOS_JSON="$T/idle-r.json" runc "$T/idle-c.json" --week 2026-W10 --write > /dev/null
idles=$(cat "$T/idle-reports/2026-W10.md" 2>&1)
idlen=$(cat "$T/idle-box/projects/zeta-vault/reports/crew/2026-W10.md" 2>&1)
has "docs, idle sibling: shared row keeps est. reading dash" "$idles" "| (confidential #1) | 2 · 4 min | — | — | — | 4 min | 4 min / 4 min | — |"
has "docs, idle sibling: shared all row matches unfenced 0 min" "$idles" "| **all** | 2 | — | — | — | **4 min** | 4 min / 4 min | 0 min |"
lacks "docs, idle sibling: shared report omits Estimated reading for rowless idle repo" "$idles" "Estimated reading"
lacks "docs, idle sibling: node report omits Estimated reading too" "$idlen" "Estimated reading"
has "docs, idle sibling: node all row keeps est. reading dash like the shared scope row" "$idlen" "| **all** | 2 | — | — | — | **4 min** | 4 min / 4 min | — |"
# a week with no row here: no node file, bar a node that keeps its reports already (its latest.md moves on)
CLAUDE_REPOS_JSON="$T/zabs.json" runc "$T/zcw.json" --week 2026-W10 --write > /dev/null
outi=$(CLAUDE_REPOS_JSON="$T/zabs.json" runc "$T/zcw.json" --week 2026-W11 --write)
has "node, idle week: a node with reports gets the week's file all the same" "$(cat "$HOME/projects/zeta-vault/reports/crew/2026-W11.md" 2>&1)" "| **all** | 0 | — | — | — | **0 min** | 0 min / 0 min | — |"
lacks "node, idle week: no row of its repo" "$(cat "$HOME/projects/zeta-vault/reports/crew/2026-W11.md" 2>&1)" "| zeta-vault |"
rm_own "$HOME/projects/zeta-vault/reports"
CLAUDE_REPOS_JSON="$T/zabs.json" runc "$T/zcw.json" --week 2026-W11 --write > /dev/null
[ -e "$HOME/projects/zeta-vault/reports" ] && bad "node, idle week: no reports folder, nothing written" "$(find "$HOME/projects/zeta-vault/reports")" || ok "node, idle week: no reports folder, nothing written"
out=$(CLAUDE_REPOS_JSON="$T/ztorn.json" runc "$T/zc.json" --week 2026-W10)
if printf '%s\n' "$out" | grep -qE "$ZNAMES|\| alpha \|"; then bad "fence: a torn registry fences every project, the open one too" "$out"
else ok "fence: a torn registry fences every project, the open one too"; fi
all2=$(printf '%s\n' "$out" | grep '^| \*\*all\*\*')
[ "$all0" = "$all2" ] && ok "fence: and still counts it all" || bad "fence: torn totals" "$all0
$all2"

# render over a made-up week (build review, round 2): a fenced project named only by a first prompt keeps its
# cost off its scope's row (in **all** alone, as each project's was), and a scope's row is merged in one order,
# so it prints what its node's **all** prints whatever order the rows came in (88 s + 1 s + 1 s: 1 min either way).
cat > "$T/render.py" <<'PYR'
import datetime as dt, importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("cr", sys.argv[1]); sp = importlib.util.spec_from_loader("cr", l)
m = importlib.util.module_from_spec(sp); l.exec_module(m)
utc = dt.timezone.utc
start = dt.datetime(2026, 3, 2, tzinfo=utc)
def row(p, sec):
    return (p, 2, sec / 60, 0, {20: sec / 60, 10: sec / 60, 30: sec / 60}, None, None, sec / 60, 0)
S = frozenset(["s-x"])
def d(order):
    rows = [row(p, sec) for p, sec in order]
    return {"tz": utc, "start": start, "end": start + dt.timedelta(days=7), "stop": start + dt.timedelta(days=7),
            "stats": {"session": set(), "path": set(), "cost": 0}, "roots": [], "files": [], "skipped": {},
            "firsts": {("/go", "kx"): 1, ("/go", "ky"): 1}, "moved": 0,
            "cost": {"kx": 1.0, "ky": 2.0, "kz": 4.0, "op": 0.5}, "rec": {}, "rec_note": "", "rec_left": [], "docs": {},
            "mr": {"iv": {}, "min": {}, "raw": 0, "docs": {}, "others": None, "viewers": 0, "newest": None,
                   "files": [], "bad": 0, "opens": 0, "unread": {}},
            "gaps": [20, 10, 30], "rows": rows, "clock": 0, "registry": ({}, False), "this_host": False,
            "scopes": {"kx": S, "ka": S, "kb": S, "ky": S, "op": None}}
c = {"gap_minutes": 20, "sensitivity": [10, 30], "read_gap_minutes": 5, "confidential_rows": "scope", "_file": "x", "lines": []}
cell = lambda t, head, i: [ln.split(" | ")[i] for ln in t.splitlines() if ln.startswith(head)]
for n, order in enumerate(([("kx", 60), ("op", 30)], [("ka", 1), ("kb", 1), ("kx", 88)], [("kx", 88), ("ka", 1), ("kb", 1)])):
    t, node = m.render(c, "2026-W10", d(order)), m.render(c, "2026-W10", d(order), scope="s-x")
    print([ln for ln in t.splitlines() if ln.startswith("| (confidential") or ln.startswith("| **all**")])
    print([ln for ln in node.splitlines() if ln.startswith("| **all**")])
    # the totals alone, as one line per order: the scope's row, the shared **all**, the node's **all**
    print("order %d: row %s, all %s, node %s" % (n, cell(t, "| (confidential", 5), cell(t, "| **all**", 5), cell(node, "| **all**", 5)))
    # one figure, whichever Python: 3.12+'s sum() of floats is compensated, so the value is the Python's, the agreement is ours
    print("order %d agrees: %s" % (n, cell(t, "| (confidential", 5) == [x.strip("*") for x in cell(node, "| **all**", 5)]
                                    == [x.strip("*") for x in cell(t, "| **all**", 5)]))
PYR
rr=$(python3 "$T/render.py" "$D/bin/crew-report" 2>&1)
has "render: a project with a row brings its cost; one named only by a first prompt does not (\$1.00, not \$3.00)" "$rr" "| (confidential #1) | 2 · 1 min | — | — | — | 1 min | 1 min / 1 min | — | \$1.00 "
has "render: its cost stays in **all**, and so does a cost-only one's (\$7.50)" "$rr" "| **all** | 4 | — | — | — | **2 min** | 2 min / 2 min | — | \$7.50 "
has "render: the node's **all** cost is its row's" "$rr" "| **all** | 2 | — | — | — | **1 min** | 1 min / 1 min | — | \$1.00 "
has "render: a scope's row reads what its node's **all** and the shared **all** read (88 s after 1 s + 1 s)" "$rr" "order 1 agrees: True"
has "render: the same with 88 s first" "$rr" "order 2 agrees: True"

# an unregistered checkout a confidential scope's glob matches is fenced too (cr-s3 review)
mkdir -p "$HOME/projects/gl/vault2/.git" "$HOME/.claude/projects/-glv"
printf '{"repos": {"alpha": {}}, "scopes": {"s-glob": {"repos": ["gl/*"], "confidential": true}}}\n' > "$T/glrepos.json"
python3 - "$HOME" <<'PYG'
import json, sys
home = sys.argv[1]
V = home + "/projects/gl/vault2"
with open(home + "/.claude/projects/-glv/g.jsonl", "w") as f:
    for i, ts in enumerate(("2026-03-03T11:00:00Z", "2026-03-03T11:05:00Z")):
        f.write(json.dumps({"type": "user", "uuid": "g%02d" % i, "sessionId": "g1", "timestamp": ts, "cwd": V, "entrypoint": "claude-vscode",
                            "origin": {"kind": "human"}, "message": {"role": "user", "content": "glob chat"}}) + "\n")
PYG
out=$(CLAUDE_REPOS_JSON="$T/glrepos.json" runc "$T/zc.json" --week 2026-W10)
if printf '%s\n' "$out" | grep -qE "vault2|gl/"; then bad "fence: a checkout only the scope's glob matches is named nowhere" "$out"
else ok "fence: a checkout only the scope's glob matches is named nowhere"; fi

# ---- the transcript mirror (evolve-mirror-readers): other hosts' sessions, read through the core ----
# peer-a (another username) and node-b (a Linux home) are mirrored, node-b under its ssh name while its rows say
# other-name; far-c and far-f have calls and no mirror, and a session of theirs moved to peer-a; far-d ran only
# `sdk-cli` ones; thismac-k is this host's kernel name; qz's nodes (a yard, an alias with `_`, a dotted name; fort, whose
# dotted ssh alias holds no word of qz's and whose mirror folder is its first label) and its repo's calls are a
# confidential scope's. A session of far-g's moved to node-b; old-peer is pulled no more and its folder stayed.
MD="$(cfg_own wharf/transcripts)"; ND="$(cfg_own wharf-runs/nodes)"; MK="$(cfg_own wharf/transcript-mirror)"
mkdir -p "$MD"; printf '%s\n' peer-a node-b box-s box-t qz-box agent@fort_box.example.net '# not' old-peer > "$MK"
mkdir -p "$ND/fort"; printf 'qz\n' > "$ND/fort/scope"; printf 'agent@fort_box.example.net\n' > "$ND/fort/ssh"
printf '{"repos": {"mira": {}, "miro": {}, "qzrepo": {}}, "scopes": {"qz": {"repos": ["qzrepo", "%s/qxci/projects/qzfar"], "confidential": true, "yard": "qz-mac"}}}\n' /home > "$T/mrepos.json"
python3 - "$HOME" "$MD" <<'PYM'
import json, os, sys
home, top = sys.argv[1:]
far = os.path.dirname(home) + "/zed"   # another username beside this one's home
n = [0]
def put(path, sid, cwd, day, entry="cli", times=("09:00", "09:05"), uuids=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        for i, t in enumerate(times):
            n[0] += 1
            f.write(json.dumps({"type": "user", "uuid": uuids[i] if uuids else "m%03d" % n[0], "sessionId": sid, "timestamp": "2026-04-%sT%s:00Z" % (day, t),
                                "cwd": cwd, "entrypoint": entry, "origin": {"kind": "human"}, "message": {"role": "user", "content": "far words"}}) + "\n")
live = "/.claude/projects/-Users-zed-projects-"
put(top + "/peer-a" + live + "mira--claude-worktrees-t/far1aaaa-1.jsonl", "far1aaaa-1", far + "/projects/mira/.claude/worktrees/t", "14")
put(top + "/peer-a/projects/transcripts/mira/2026-04-14-far1aaaa.jsonl", "far1aaaa-1", far + "/projects/mira", "14", uuids=["m001", "m002"])   # the archive's copy
put(top + "/peer-a" + live + "qzrepo/sec1.jsonl", "sec1", far + "/projects/qzrepo", "14")
put(top + "/node-b/.claude/projects/-home-qxci-projects-miro/lin1.jsonl", "lin1", os.sep + "home/qxci/projects/miro", "15", times=("10:00", "10:07"))
# node-b's other name has only an archived copy left; a folder in a login dir is no project, whatever repo it is named after
put(top + "/node-b/projects/transcripts/miro/2026-04-15-lin2bbbb.jsonl", "lin2bbbb-2", os.sep + "home/qxci/projects/miro", "15", uuids=["m101", "m102"], times=("10:01", "10:02"))
put(top + "/peer-a" + live + "mira/mem.jsonl", "mem", far + "/.claude/projects/-Users-zed-projects-qzrepo/memory", "16")
put(top + "/peer-a" + live + "mira/moved.jsonl", "moved", far + "/projects/mira", "16", times=())
put(top + "/node-b/.claude/projects/-home-qxci-projects-miro/both.jsonl", "both", os.sep + "home/qxci/projects/miro", "16", times=())
put(top + "/old-peer" + live + "mira/past.jsonl", "past", far + "/projects/mira", "01", times=())
# far-g's one more, there alone this week: node-b's folder holds more of other-name's, so it is still other-name's
put(top + "/node-b/.claude/projects/-home-qxci-projects-miro/gone.jsonl", "gone", os.sep + "home/qxci/projects/miro", "16", times=())
# sdk1's host goes by sdk-host, its folder by box-s: a session no one typed in tells whose folder it is too
put(top + "/box-s/.claude/projects/-home-qxci-projects-miro/sdk1.jsonl", "sdk1", os.sep + "home/qxci/projects/miro", "16", entry="sdk-cli", times=())
# a session `pickup` moved here from far-c: a fork under its own id, its rows still under the old one
# tie1 and tie2 tie for box-t; peer-a's old folder holds two of its sessions and one of far-u's
for box, sid in (("box-t", "tie1"), ("box-t", "tie2"), ("old-a", "pa1"), ("old-a", "pa2"), ("old-a", "fu1")):
    put(top + "/%s/.claude/projects/-home-qxci-projects-miro/%s.jsonl" % (box, sid), sid, os.sep + "home/qxci/projects/miro", "16", times=())
with open(top + "/node-b/.claude/projects/-home-qxci-projects-miro/gone.jsonl", "a") as f:
    f.write("[" * 200000 + "\n")   # nested past the parser's depth: one line lost, never the report
# an open repo's session that went into a repo its scope lists as that host spells it: no row may name it
put(top + "/node-b/.claude/projects/-home-qxci-projects-miro/went.jsonl", "went", os.sep + "home/qxci/projects/qzfar", "16", times=("13:00", "13:04"))
went = top + "/node-b/.claude/projects/-home-qxci-projects-miro/went.jsonl"
with open(went) as f:
    lines = [json.loads(x) for x in f]
lines[0]["message"]["content"] = "<command-name>/qz-invoice</command-name>"   # the session's first line, a command of that repo's
with open(went, "w") as f:
    f.writelines(json.dumps(x) + "\n" for x in lines)
# the same, into a checkout of the scope's that stands in no projects folder: no row, and no command named
off = top + "/node-b/.claude/projects/-home-qxci-projects-miro/off.jsonl"
put(off, "off", os.sep + "home/qxci/work/qzrepo", "16", times=("17:00", "17:04"))
with open(off) as f:
    lines = [json.loads(x) for x in f]
lines[0]["message"]["content"] = "<command-name>/off-invoice</command-name>"
with open(off, "w") as f:
    f.writelines(json.dumps(x) + "\n" for x in lines)
# a prompt with no cwd is its transcript's repo's, whatever scope is confidential
bare = top + "/node-b/.claude/projects/-home-qxci-projects-miro/bare.jsonl"
put(bare, "bare", None, "17", times=("15:00", "15:03"))
with open(bare) as f:
    lines = [{k: v for k, v in json.loads(x).items() if k != "cwd"} for x in f]
with open(bare, "w") as f:
    f.writelines(json.dumps(x) + "\n" for x in lines)
fork = home + "/.claude/projects/-moved/fork1.jsonl"
put(fork, "fork1", home + "/projects/mira", "17", times=("11:00", "11:02"))
with open(fork, "a") as f:
    f.write(json.dumps({"type": "forked-from", "sessionId": "fork1", "from": {"sessionId": "was1", "host": "far-c"}, "cutoff": "2026-04-17T11:30:00Z", "records": 2}) + "\n")
os.utime(top + "/old-peer" + live + "mira/past.jsonl", (1.7e9, 1.7e9))
os.makedirs(top + "/qz-box/.claude/projects", exist_ok=True)
os.makedirs(top + "/fort-box/.claude/projects", exist_ok=True)
PYM
cat > "$T/usage-mirror" <<'STUB'
import csv, importlib.machinery as m, importlib.util as u, os
l = m.SourceFileLoader("real_usage", os.environ["REAL_USAGE"]); s = u.spec_from_loader("real_usage", l); real = u.module_from_spec(s); l.exec_module(real)
host_fencer = real.host_fencer   # the rule the names are judged by is usage-report's own
def this_host():
    return "thismac-k"
def data_dir():
    return "/nowhere"
def load_rows(c, a, b):
    with open(os.environ["STUB_CSV"], newline="") as f:
        return list(csv.DictReader(f))
STUB
cat > "$T/mirror.csv" <<'CSV'
day,host,session,project,entry,calls,cost
2026-04-16,Peer-A.example,far1aaaa-1,mira,cli,3,1.25
2026-04-16,Peer-A.example,far1aaaa-1,mira,claude-vscode,1,0.754
2026-04-16,other-name,lin2bbbb-2,miro,cli,2,0.50
2026-04-16,other-name,sec7,qzrepo,cli,1,0.40
2026-04-16,other-name,sec8,qzrepo,cli,1,0.40
2026-04-16,other-name,sec9,qzrepo,cli,1,0.40
2026-04-16,thismac-k,own1,mira,cli,7,1.00
2026-04-16,far-c,moved,mira,cli,1,0.10
2026-04-16,far-c,zz5,mira,cli,1,0.10
2026-04-16,far-c,zz1,mira,claude-vscode,4,2.00
2026-04-16,far-f,moved,mira,cli,30,3.00
2026-04-16,far-f,zz9,mira,cli,40,9.00
2026-04-16,other-name,lin1,miro,cli,1,0.10
2026-04-16,other-name,both,miro,cli,1,0.10
2026-04-16,far-g,both,miro,cli,1,0.10
2026-04-16,far-g,zz11,miro,cli,50,5.00
2026-04-16,far-g,gone,miro,cli,2,0.20
2026-04-16,far-c,was1,mira,cli,35,3.50
2026-04-16,sdk-host,sdk1,miro,sdk-cli,2,0.20
2026-04-16,sdk-host,zz13,miro,cli,8,0.80
2026-04-16,old-peer,zz12,mira,cli,60,6.00
2026-04-16,far-d,zz2,miro,sdk-cli,9,3.00
2026-04-16,far-e,zz3,qzrepo,cli,5,4.00
2026-04-16,qz-agent,zz4,mira,cli,3,2.00
2026-04-16,qz-mac,zz6,mira,cli,1,1.00
2026-04-16,qz_box2,zz7,mira,cli,1,1.00
2026-04-16,qz-vm.example.net,zz8,mira,cli,1,1.00
2026-04-16,Fort_box.example,zz10,mira,cli,1,1.00
2026-04-17,far-k,was1,mira,cli,11,1.10
2026-04-18,far-k,was1,mira,cli,7,0.70
2026-04-16,tie-host,tie1,miro,cli,1,0.10
2026-04-16,tie-host,zz14,miro,cli,4,0.40
2026-04-16,far-t,tie2,miro,cli,1,0.10
2026-04-16,far-t,zz15,miro,cli,9,0.90
2026-04-16,Peer-A.example,pa1,miro,cli,1,0.10
2026-04-16,Peer-A.example,pa2,miro,cli,1,0.10
2026-04-16,far-u,fu1,miro,cli,1,0.10
2026-04-16,far-u,zz16,miro,cli,6,0.60
CSV
printf '2026-04-16,far-x,zz17,%s/qxci/projects/qzfar,cli,2,0.50\n' /home >> "$T/mirror.csv"   # keyed by a path the scope lists: far-x unnamed
printf '2026-04-16,far-y,zz18,%s/qxci/work/qzrepo,cli,1,0.25\n2026-04-16,far-z,zz19,fleet/qzrepo,cli,1,0.25\n' /home >> "$T/mirror.csv"   # …nor by its repo kept elsewhere
printf '{"chrome": "%s/no-such-chrome"}\n' "$T" > "$T/mir.json"
mrun() { CLAUDE_REPOS_JSON="$T/mrepos.json" REAL_USAGE="$D/bin/usage-report" STUB_CSV="$T/mirror.csv" CREW_REPORT_USAGE_REPORT="$T/usage-mirror" runc "$T/mir.json" --week 2026-W16 "$@"; }
out=$(mrun)
has "mirror: a file under another username is its repo's row, its archive copy counted once" "$out" "| mira | 4 · 7 min |"
has "mirror: a Linux home's too" "$out" "| miro | 6 · 10 min |"
has "mirror: the header names the hosts the minutes cover" "$out" "and the transcript mirror of (confidential), box-s, box-t, node-b, old-a, peer-a; login dirs"
has "mirror: a host with interactive calls and no mirror is said, an sdk one not; a scope's calls and its node unnamed" "$out" "unmirrored_interactive: (confidential) 15 calls"
has "mirror: …with its calls, bar those of a session a mirrored folder holds or pickup moved here" "$out" "; far-c 5 calls, "
has "mirror: …and a host half of whose sessions moved to a mirrored one is still said" "$out" "; far-f 40 calls, "
has "mirror: …to one mirrored under another name too" "$out" "; far-g 50 calls, "
has "mirror: …and a session picked up here counts from the day after its last prompt here" "$out" "; far-k 7 calls, "
has "mirror: …and a folder two hosts tie for is neither's" "$out" "; far-t 9 calls, "
has "mirror: …nor one's for a session, where a mirrored host has more in it" "$out" "; far-u 6 calls, "
lacks "mirror: …and a folder that holds only a host's sdk sessions is that host's" "$out" "sdk-host"
has "mirror: …and a host no longer pulled, whatever folder it left" "$out" "; old-peer 60 calls, "
has "mirror: …and that session's first command is unnamed" "$(echo "$out" | grep "^Sessions by first prompt")" "(confidential) 3"
has "mirror: a folder in the other host's login dir is no project, nor a repo a scope lists as its host spells it" "$out" "| ? | 6 · 13 min |"
for w in far-d far-e far-x far-y far-z off-invoice qz fort Fort other-name Peer-A thismac-k; do lacks "mirror: $w in no line" "$out" "$w"; done
out=$(mrun --this-host)
has "mirror: --this-host reads no mirror" "$out" "| mira | 2 · 2 min |"
lacks "mirror: …and lists no unmirrored host" "$out" "unmirrored_interactive"
CLAUDE_REPOS_JSON="$T/mrepos.json" REAL_USAGE="$D/bin/usage-report" STUB_CSV="$T/mirror.csv" CREW_REPORT_USAGE_REPORT="$T/usage-mirror" CREW_REPORT_CONFIG="$T/mir.json" python3 - "$D/bin/crew-report" <<'PYM' && ok "mirror: each repo's cost is the CSV's sum; no confidential file handed over; a torn registry reads no mirror" || bad "mirror: sums or fence" "see the python error above"
import csv, importlib.machinery as m, importlib.util as u, os, sys
l = m.SourceFileLoader("cr", sys.argv[1]); s = u.spec_from_loader("cr", l); cr = u.module_from_spec(s); l.exec_module(cr)
c = cr.load_config()
d = cr.week_data(c, "2026-W16")
want = {}
for r in csv.DictReader(open(os.environ["STUB_CSV"], newline="")):
    key = "?" if r["project"].startswith("/") else r["project"]
    want[key] = want.get(key, 0) + float(r["cost"])
assert set(d["cost"]) == set(want) and all(abs(d["cost"][k] - v) <= 0.01 for k, v in want.items()), (d["cost"], want)
assert not any("qzrepo" in f for f in d["files"]) and sum("wharf/transcripts" in f for f in d["files"]) == 17, d["files"]
un = d["unmirrored_interactive"]
assert set(un) == {"far-c", "far-f", "far-g", "far-k", "far-t", "far-u", "tie-host", "old-peer", "(confidential)"} and un["far-c"][0] == 5 and abs(un["far-c"][1] - 2.1) < 0.01, un
assert un["far-f"] == [40, 9.0] and un["(confidential)"] == [15, 10.0], un
head = [x for x in cr.render(c, "2026-W16", d, scope="qz").splitlines() if x.startswith("Minutes cover")]
assert len(head) == 1 and head[0].endswith("; no other host's session in one of its own checkouts is read.") and "mirror" not in head[0], head
assert cr.host_label("agent@192.0.2.5") == "192-0-2-5", cr.host_label("agent@192.0.2.5")
cr.common.read_registry = lambda path=None: (None, True)
d = cr.week_data(c, "2026-W16")
assert not any("wharf/transcripts" in f for f in d["files"]) and set(d["unmirrored_interactive"]) == {"(confidential)"}, d["unmirrored_interactive"]
line = [x for x in cr.render(c, "2026-W16", d).splitlines() if x.startswith("unmirrored")]
assert len(line) == 1 and line[0].endswith("the transcript mirror was not opened, the registry cannot be read."), line
cr.common.read_registry, cr.common.overlay_installed = lambda path=None: (None, False), lambda *a: True
d = cr.week_data(c, "2026-W16")   # no registry beside an overlay: nothing to fence by, so as torn
assert not any("wharf/transcripts" in f for f in d["files"]) and d["mirror_unread"], d["mirror_unread"]
PYM
# push-p and the host behind push-q (its rows say pq-host) push some sessions and are not pulled: psh1 and psh2 have copies;
# zz21 stayed home, zz22's copy aged out, zz23 is pq-host's own at home
for f in push-p/psh1 push-q/psh2; do
  mkdir -p "$(cfg_own "wharf/transcripts/${f%/*}/.claude/projects/-home-qxci-projects-miro")"
  printf '{"type": "user", "uuid": "%s", "sessionId": "%s", "timestamp": "2026-04-16T19:00:00Z", "cwd": "%s/qxci/projects/miro", "entrypoint": "cli", "origin": {"kind": "human"}, "message": {"role": "user", "content": "far words"}}\n' \
    "${f#*/}" "${f#*/}" /home > "$(cfg_own "wharf/transcripts/${f%/*}/.claude/projects/-home-qxci-projects-miro/${f#*/}.jsonl")"
done
cat >> "$T/mirror.csv" <<'CSV'
2026-04-16,push-p,psh1,miro,cli,100,1.00
2026-04-16,push-p,zz21,miro,cli,20,0.20
2026-04-13,push-p,zz22,mira,cli,3,0.03
2026-04-16,pq-host,psh2,miro,cli,200,2.00
2026-04-16,pq-host,zz23,miro,cli,17,0.17
CSV
out=$(mrun)
has "push: a pushing host is among the mirrored ones" "$out" "old-a, peer-a, push-p, push-q; login dirs"
has "push: …its sessions at home and aged out are said, the one it sent not" "$out" "; push-p 23 calls, "
has "push: …and one whose folder has another name" "$out" "; pq-host 17 calls, "
has "push: …by a line true of both" "$out" "no transcript mirror here is known to hold them."
for w in Peer-A other-name sdk-host; do lacks "push: a pulled host is as before ($w)" "$out" "$w"; done
printf '%s\n' push-p push-q peer-a node-b box-s box-t > "$MK"
out=$(mrun)
for w in "; push-p " pq-host; do lacks "push: …the same host pulled is skipped whole ($w)" "$out" "$w"; done
rm_own "$MD"; rm_own "$ND"; rm -f "$MK"

exit $rc
