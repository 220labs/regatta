#!/usr/bin/env bash
# evolve's suite (Evolve S2): `evolve probes`, the owner's answer surface end to end at zero tokens.
# The journey runs on its own scratch repo; here under a scratch config dir and state folder, with this
# checkout's keel (every stage holds) and a copy of it from before local_href (the link and render
# stages fail, naming the symptom). No network, no `claude`, nothing live written.
#   bash modules/aurora/tests/evolve.sh
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
set -u
D="$(cd "$(dirname "$0")/.." && pwd -P)"
E="$D/bin/evolve"; K="$D/../keel"
T="$(mktemp -d)"; T="$(cd "$T" && pwd -P)"
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
trap '[ -n "${KEEP:-}" ] || rm -rf "$T"' EXIT; [ -n "${KEEP:-}" ] && echo "scratch $T"
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(EVOLVE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(MEMO_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
export REGATTA_CONFIG="$T/config" EVOLVE_STATE="$T/state" GIT_CONFIG_GLOBAL="$T/gitconfig" PLAN_CACHE_DIR="$T/plan"   # helm's board: none here
printf '[user]\n\tname = t\n\temail = t@example.invalid\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
mkdir -p "$(cfg_own)"
fails=0
# local check(): prints two-space ok and multi-line got/want (kept as variant of suite.sh)
check() {
  broke check "$@" && { fails=$((fails+1)); return; }
  if [ "$1" = "$2" ]; then echo "  ok  $3"; else echo "  FAIL $3"; echo "       got:  $1"; echo "       want: $2"; fails=$((fails + 1)); fi
}
st() { python3 -c 'import json, sys; d = json.load(sys.stdin); print(" ".join("%s:%s" % (s["stage"], "ok" if s["ok"] else "FAIL") for s in d["journey"]))'; }

echo "probes — the journey on this checkout's keel"
out=$("$E" probes --json); rc=$?
check "$rc $(echo "$out" | st)" "0 board:ok link:ok render:ok saved:ok ingested:ok resumed:ok" "every stage holds: board, link, render, saved, ingested, resumed"
check "$(echo "$out" | python3 -c 'import json,sys; print(json.load(sys.stdin)["not_probed"][:12])')" "not probed: " "  what no script can probe, said in every run"
check "$(wc -l < "$T/state/probes.jsonl" | tr -d ' ')" 1 "  one record line a run"
check "$(grep -c 'probe decision\|the target' "$T/state/probes.jsonl")" 0 "  the record holds verdicts and counts, never a doc's text"
"$E" probes --no-record > "$T/out.txt"; check "$? $(wc -l < "$T/state/probes.jsonl" | tr -d ' ')" "0 1" "--no-record: nothing appended"
check "$(tail -1 "$T/out.txt")" "probes: every stage holds" "  the text form's last line"

echo "probes — a keel from before local_href (every course page's file links were text)"
mkdir -p "$T/oldkeel/bin"; cp -R "$K/lib" "$T/oldkeel/lib"
python3 - "$K/bin/keel" "$T/oldkeel/bin/keel" <<'PY'
import sys
s = open(sys.argv[1]).read()
# keel's inline() substitutes local links by INLINE_LOCAL_RE since helm-ui S9 (LOCAL_LINK_RE before): drop either
s = s.replace("    s = LOCAL_LINK_RE.sub(local, s)\n", "").replace("    s = INLINE_LOCAL_RE.sub(local, s)\n", "")
s = s.replace("def local_href(", "def _gone_local_href(")
open(sys.argv[2], "w").write(s)
PY
out=$(REGATTA_HOME="$(cd "$D/../.." && pwd -P)" EVOLVE_KEEL="$T/oldkeel/bin/keel" "$E" probes --json --no-record); rc=$?   # the copy finds the core by REGATTA_HOME
check "$rc $(echo "$out" | st)" "1 board:ok link:FAIL render:FAIL saved:ok ingested:ok resumed:ok" "link and render fail, the rest holds: exit 1"
check "$(echo "$out" | python3 -c 'import json,sys; print([s["detail"] for s in json.load(sys.stdin)["journey"] if s["stage"] == "render"][0].split("; ")[1])')" \
  "1 local link, 1 shown as text, not a link" "  the render stage names the symptom, read from the page's visible text"

echo "probes --doc — a real doc, read-only"
mkdir -p "$T/r/docs"; git -C "$T/r" init -q; printf 'x\n' > "$T/r/docs/t.md"; git -C "$T/r" add -A; git -C "$T/r" commit -qm i
git -C "$T/r" remote add origin https://github.com/acme/r.git; git -C "$T/r" update-ref refs/remotes/origin/main HEAD
printf '# A doc\n\nSee [t](%s/docs/t.md#L1), [gone](%s/docs/gone.md) and [new](%s/docs/new.md).\n\n- **D1 — One**\n  - A — a\n  - B — b\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n' "$T/r" "$T/r" "$T/r" > "$T/r/docs/d.md"
printf 'n\n' > "$T/r/docs/new.md"; cp "$T/r/docs/d.md" "$T/d.before"
out=$("$E" probes --doc "$T/r/docs/d.md" --json --no-record); rc=$?
check "$rc" 1 "a doc with a dead link: exit 1"
check "$(echo "$out" | python3 -c 'import json,sys; d=json.load(sys.stdin)["docs"][0]["stages"][0]; print(d["ok"], d["detail"])')" \
  "False 3 local links: 2 open here, 1 with a GitHub address; open nothing here: gone.md; no GitHub address (on no origin ref): new.md" \
  "  the link stage names the link that opens nothing and the one GitHub cannot show"
check "$(cmp -s "$T/d.before" "$T/r/docs/d.md" && echo same) $(ls "$T/r/docs" | tr '\n' ' ')" "same d.md new.md t.md " "  the doc untouched, nothing written beside it"
out=$("$E" probes --doc "$T/no-such.md" --json --no-record); check "$? $(echo "$out" | python3 -c 'import json,sys; print(json.load(sys.stdin)["docs"][0]["stages"][0]["detail"])')" "1 no such file" "a doc that is not there: exit 1"

echo "probes --doc — a confidential scope's doc is fenced (S2's landing review, finding 10; repo named since names-open S8)"
mkdir -p "$T/p/sec/docs" "$(cfg_own regatta)"; cp "$T/r/docs/d.md" "$T/p/sec/docs/secret-plan.md"
printf '%s\n' "$T/p" > "$(cfg_own regatta/projects)"
printf '{"repos": {"sec": {}}, "scopes": {"s": {"repos": ["sec"], "confidential": true}}}\n' > "$T/repos.json"
out=$(CLAUDE_REPOS_JSON="$T/repos.json" "$E" probes --doc "$T/p/sec/docs/secret-plan.md" --json); rc=$?
check "$rc $(echo "$out" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(len(d["docs"]), d["fenced"], d["fenced_repos"])')" "0 0 1 ['sec']" "  doc neither probed nor named; repo named in fenced_repos"
txt=$(CLAUDE_REPOS_JSON="$T/repos.json" "$E" probes --doc "$T/p/sec/docs/secret-plan.md" --no-record)
check "$(printf '%s\n' "$txt" | grep -c '^1 doc of a confidential scope (sec): fenced, not probed here$') $(printf '%s\n' "$txt" | grep -c 'secret-plan')" "1 0" "  text form names the repo, never the doc"
printf '{"repos": {"sec": {}, "/srv/a\\u0000b": {}}, "scopes": {"s": {"repos": ["sec"], "confidential": true}}}\n' > "$T/repos-nul.json"
out=$(CLAUDE_REPOS_JSON="$T/repos-nul.json" "$E" probes --doc "$T/p/sec/docs/secret-plan.md" --json --no-record); rc=$?
check "$rc $(echo "$out" | python3 -c 'import json,sys; print(json.load(sys.stdin)["fenced_repos"])')" "0 ['sec']" "  a registry key that is no path beside it: the same answer"
printf '{"repos": {"sec": {}, "a\\u0000b": {}}, "scopes": {"s": {"repos": ["sec", "a\\u0000b"], "confidential": true}}}\n' > "$T/repos-nul2.json"
out=$(CLAUDE_REPOS_JSON="$T/repos-nul2.json" "$E" probes --doc "$T/r/docs/d.md" --json --no-record); rc=$?
check "$rc $(echo "$out" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["fenced"], d["fenced_repos"])')" "0 1 []" "  one the scope lists: every doc fenced, no repo named, the run finished"
check "$(grep -c 'secret-plan' "$T/state/probes.jsonl")" 0 "  its doc name in no record (the record is global)"
git -C "$T/p/sec" init -q; git -C "$T/p/sec" -c user.name=t -c user.email=t commit -q --allow-empty -m x
git -C "$T/p/sec" worktree add -q "$T/srv/larkspur-wt"; mkdir -p "$T/srv/larkspur-wt/docs" "$T/abs/acme/docs"
cp "$T/r/docs/d.md" "$T/srv/larkspur-wt/docs/p.md"; cp "$T/r/docs/d.md" "$T/abs/acme/docs/p.md"
printf '{"repos": {"sec": {}, "%s": {}}, "scopes": {"s": {"repos": ["sec", "%s"], "confidential": true}}}\n' "$T/abs/acme" "$T/abs/acme" > "$T/two.json"
out=$(CLAUDE_REPOS_JSON="$T/two.json" "$E" probes --doc "$T/srv/larkspur-wt/docs/p.md" --doc "$T/abs/acme/docs/p.md" --json --no-record)
check "$(echo "$out" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["fenced"], d["fenced_repos"])')" "2 ['acme', 'sec']" \
  "  a linked checkout goes by its repo, a repo registered by path by its folder's name, never the path"
head -c 20 "$T/repos.json" > "$T/torn.json"
out=$(CLAUDE_REPOS_JSON="$T/torn.json" "$E" probes --doc "$T/r/docs/d.md" --json --no-record)
check "$(echo "$out" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(len(d["docs"]), d["fenced"], d["fenced_repos"])')" "0 1 []" "  a torn registry fences every doc and names no repo"
rm -f "$(cfg_own regatta/projects)"

echo "probes --board — keel open's rows with decisions open alone"
cat > "$T/listkeel" <<'PY2'
import json, os, sys
if __name__ != "__main__":   # evolve's keel_mod loads its keel as a module: be the real one
    import importlib.machinery, importlib.util
    spec = importlib.util.spec_from_loader("real_keel", importlib.machinery.SourceFileLoader("real_keel", os.environ["REAL_KEEL"]))
    real = importlib.util.module_from_spec(spec); spec.loader.exec_module(real); globals().update(vars(real))
elif sys.argv[1:2] == ["open"]:
    if os.environ.get("LISTED"):   # a file of rows, or no such file: keel open fails
        sys.exit(open(os.environ["LISTED"]).read() and print(open(os.environ["LISTED"]).read()))
    print(json.dumps([{"path": "/no-such/docs/postmortem.md", "kind": "post-mortem"},
                      {"path": "/no-such/docs/plan.md", "kind": "approved"}]))
    sys.exit(0)
else:
    os.execv(sys.executable, [sys.executable, os.environ["REAL_KEEL"]] + sys.argv[1:])
PY2
out=$(REAL_KEEL="$K/bin/keel" EVOLVE_KEEL="$T/listkeel" "$E" probes --board --json --no-record); rc=$?
check "$rc $(echo "$out" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["docs"]))')" "0 0" "  a post-mortem or an approved plan is no doc to answer"

echo "probes --board — the published board's scheduled clock, from any host"
cat > "$T/published-reader" <<'PY'
import os, sys
assert sys.argv[1:] == ["board", "--published"]
print(open(os.environ["PUBLISHED_CLOCK"]).read())
PY
export EVOLVE_HELM="$T/published-reader" PUBLISHED_CLOCK="$T/published.json"
printf '{"configured": false}\n' > "$PUBLISHED_CLOCK"
bf() { REAL_KEEL="$K/bin/keel" EVOLVE_KEEL="$T/listkeel" "$E" probes --board --json --no-record > "$T/bf.json"; echo "$? $(python3 -c 'import json,sys; print(" | ".join("%s %s %s" % (s["stage"], s["ok"], s["detail"]) for s in json.load(open(sys.argv[1]))["board"]))' "$T/bf.json")"; }
aged() { mkdir -p "$T/plan/overview"; printf 'just rendered locally\n' > "$T/plan/overview/index.html"; python3 -c 'import json,sys,time; json.dump(dict(configured=True, at=time.time() - 60 * float(sys.argv[2]), role="primary"), open(sys.argv[1], "w"))' "$PUBLISHED_CLOCK" "$1"; }
check "$(bf)" "0 board_fresh True no published board configured" "no configured board: passes, whatever this host renders"
aged 5; case "$(bf)" in ("0 board_fresh True the board was published "*" min ago") ok=1;; (*) ok=0;; esac; check "$ok" 1 "a publication 5 min old: passes"
aged 170; case "$(bf)" in ("0 board_fresh True "*) ok=1;; (*) ok=0;; esac; check "$ok" 1 "  170 min old, inside the 180: passes"
aged 180; check "$(bf)" "1 board_fresh False the board was last published 3.0 h ago, at least 180 min" "three hours stopped: fails beside a fresh local render"
REAL_KEEL="$K/bin/keel" EVOLVE_KEEL="$T/listkeel" "$E" probes --board > "$T/out.txt"
check "$? $(sed -n 's/^  FAIL *//p' "$T/out.txt")" "1 board_fresh the board was last published 3.0 h ago, at least 180 min" "  the text form's FAIL line, which the nightly step reads"
check "$(tail -1 "$T/state/probes.jsonl" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["ok"], [(s["stage"], s["ok"]) for s in d["board"]])')" "False [('board_fresh', False)]" "  and the run's record"
"$E" probes --json --no-record > "$T/nb.json"; check "$? $(python3 -c 'import json,sys; print("board" in json.load(open(sys.argv[1])))' "$T/nb.json")" "0 False" "  without --board: no such stage, whatever the board's age"
aged 11520; check "$(bf)" "1 board_fresh False the board was last published 192.0 h ago, at least 180 min" "eight days stopped: still fails"
aged 5; python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["role"]="manual"; json.dump(d, open(p,"w"))' "$PUBLISHED_CLOCK"
check "$(bf)" "1 board_fresh False the published board has no scheduled publisher stamp" "a manual publication cannot hide a stopped poll"
printf '{broken\n' > "$PUBLISHED_CLOCK"
check "$(bf)" "1 board_fresh False the published board clock cannot be read" "a torn published clock fails"
cat > "$T/no-helm.py" <<'PY'
import importlib.machinery, importlib.util, sys
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("evolve_no_helm", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)
m.common.tool = lambda name, *a, **k: None   # an install with no helm module
s = m.board_fresh()
print(s["ok"], s["detail"])
PY
out=$(env -u EVOLVE_HELM python3 "$T/no-helm.py" "$E")
check "$out" "True helm is not installed: no board to check" "no helm installed: there is no board to be stale"

echo "probes --board — the docs it takes"
aged 5; mkdir -p "$T/b"
for n in one two; do printf '# %s\n\nSee [x](%s/b/%s-target.md).\n\n- **D1 — One**\n  - A — a\n  - B — b\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n' "$n" "$T" "$n" > "$T/b/$n.md"; done
sed 's/- A — a/- A — <fill: the first option>/; /^See/d' "$T/b/one.md" > "$T/b/draft.md"
sed '/^See/d' "$T/b/one.md" > "$T/b/shut.md"
rows() { python3 -c 'import json,sys; print(json.dumps([{"path": p, "kind": "decisions"} for p in sys.argv[1:]]))' "$@" > "$T/rows.json"; }
bd() { LISTED="$T/rows.json" REAL_KEEL="$K/bin/keel" EVOLVE_KEEL="$T/listkeel" "$E" probes --board --no-record "$@" > "$T/bd.txt" 2>&1; echo "$?"; }
git init -q "$T/b"; git -C "$T/b" commit -q --allow-empty -m start
rows "$T/b/gone.md" "$T/b/draft.md" "$T/b/one.md" "$T/b/two.md"
check "$(bd --limit 1) $(grep -c '^one.md:$' "$T/bd.txt") $(grep -c '^\(gone\|two\).md:$' "$T/bd.txt")" "1 1 0" "one gone since the listing and a draft with a blank take no place in the limit, and fail nothing"
check "$(grep -c '^not probed, a draft with a blank left to fill: draft.md$' "$T/bd.txt")" 1 "  the draft is named"
python3 - "$T/b" <<'PY2'
import pathlib, subprocess, sys
b = pathlib.Path(sys.argv[1]); draft = (b / "draft.md").read_text(); full = draft.replace("<fill: the first option>", "a")
dated = lambda text: text.replace("- **D1", "Status: proposed — 0 of 1 decisions answered · handed over 2026-12-20\n\n- **D1")
def put(name, text):
    (b / name).write_text(text)
    for args in (["--literal-pathspecs", "add", "--", name], ["commit", "-qm", "a doc"]):
        subprocess.run(["git", *args], cwd=b, check=True)
for name in ("given.md", ":odd.md"):
    put(name, dated(full)); put(name, dated(draft))
put("plain.md", full); put("plain.md", draft)   # no Status line, as many a doc
put("scaffold.md", dated(draft))                # as keel choice dates it, before a blank is filled
PY2
for n in given plain :odd; do
  rows "$T/b/$n.md"
  check "$(bd) $(grep -c "^  FAIL render   $n.md: 0 fields for 1 decision" "$T/bd.txt")" "1 1" "  $n.md, filled once, gained a blank and lost its fields: a failed render, no draft"
done
rows "$T/b/scaffold.md"
check "$(bd) $(grep -c '^not probed, a draft with a blank left to fill: scaffold.md$' "$T/bd.txt")" "0 1" "  keel choice's own date on a doc never filled is no hand-over: a draft"
mkdir -p "$T/nolog"; printf '#!/bin/sh\ncase " $* " in (*" log -50 "*) kill -9 $$;; esac\nexec "%s" "$@"\n' "$(command -v git)" > "$T/nolog/git"; chmod +x "$T/nolog/git"
rows "$T/b/given.md"
check "$(PATH="$T/nolog:$PATH" bd) $(grep -c '^  FAIL render   given.md: ' "$T/bd.txt")" "1 1" "  git does not answer: judged by its render, never passed over as a draft"
rows "$T/b/gone.md" "$T/b/draft.md" "$T/b/one.md" "$T/b/two.md"
check "$(bd) $(sed -n 's/^  FAIL link *\([a-z]*.md\): 1 local link.*/\1/p' "$T/bd.txt" | tr '\n' ' ')" "1 one.md two.md " "  each FAIL line names its doc"
if [ "$(id -u)" != 0 ]; then
  rows "$T/b/shut.md"; chmod 000 "$T/b/shut.md"
  check "$(bd) $(grep -c '^  FAIL link     shut.md: the doc cannot be read: ' "$T/bd.txt")" "1 1" "a listed doc that does not open: its own failed stage, the run goes on"
fi
mkfifo "$T/b/pipe.md"; python3 - "$E" "$T/b/pipe.md" > "$T/pipe.txt" 2>&1 <<'PY2'
import subprocess, sys
r = subprocess.run([sys.executable, sys.argv[1], "probes", "--doc", sys.argv[2], "--no-record"], capture_output=True, text=True, timeout=300)
print(r.returncode, "pipe.md: no such file" in r.stdout)
PY2
check "$(cat "$T/pipe.txt")" "1 True" "--doc on a pipe: no file, never a read that waits for ever"
rm -f "$T/rows.json"
check "$(bd) $(grep -c '^  FAIL docs     keel open gave no list of docs (exit 1: FileNotFoundError): none probed$' "$T/bd.txt")" "1 1" "keel open fails: a failed stage, the error's type alone (its text may name a fenced path), never a green run with no doc probed"
printf '{"repos": {"sec": {}}, "scopes": {"s": {"repos": ["sec"], "confidential": true}}}\n' > "$T/repos.json"; printf '%s\n' "$T/p" > "$(cfg_own regatta/projects)"
rows "$T/p/sec/docs/secret-plan.md" "$T/b/one.md"
check "$(CLAUDE_REPOS_JSON="$T/repos.json" bd --limit 1) $(grep -c '^one.md:$' "$T/bd.txt") $(grep -c '^1 doc of a confidential scope' "$T/bd.txt")" "1 1 1" "a fenced doc takes no place in the limit, still counted"
rm "$T/p/sec/docs/secret-plan.md"; printf '{"repos": {}}\n' > "$T/repos.json"; git init -q "$T/p/demo"; mkdir -p "$T/p/demo/docs/record"
for f in plan-2026-12-01 crash-postmortem-2026-12-02 calm-postmortem-2026-12-03 record/old-2026-12-04; do sed '/^See/d; s/^# one$/# '"${f##*/}"'\n\nStatus: open — a case/' "$T/b/one.md" > "$T/p/demo/docs/$f.md"; done
python3 - "$T/p/demo/docs" <<'PY2'
import os, pathlib, sys
d = pathlib.Path(sys.argv[1]); calm = d / "calm-postmortem-2026-12-03.md"
calm.write_text(calm.read_text().split("- **D1")[0])
os.utime(d / "crash-postmortem-2026-12-02.md", (1000000000, 1000000000))
PY2
CLAUDE_REPOS_JSON="$T/repos.json" "$E" probes --board --no-record > "$T/bd.txt" 2>&1
check "$? $(grep '\.md:$' "$T/bd.txt" | tr '\n' ' ')" "0 plan-2026-12-01.md: crash-postmortem-2026-12-02.md: " "the real keel open: a post-mortem's open decisions count too, newest first; one with none and the archive stay out"
rm -f "$(cfg_own regatta/projects)"

echo "probes — no keel"
EVOLVE_KEEL="$T/no-keel" "$E" probes --no-record > /dev/null 2> "$T/err"; rc=$?
check "$rc $(grep -c 'keel' "$T/err")" "2 1" "a keel that is not there: exit 2, one line"

echo; [ "$fails" -eq 0 ] && echo "evolve: all ok" || { echo "evolve: $fails failed"; exit 1; }
