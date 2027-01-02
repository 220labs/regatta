#!/usr/bin/env bash
# Landing questions in build digests. No server, network or caller HOME/config state.
set -eu
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
export HOME="$T/home" REGATTA_CONFIG="$T/config" PYTHONDONTWRITEBYTECODE=1
mkdir -p "$HOME" "$(cfg_own)"
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS DISPATCH_BRIEF
. "$B/../tests/config.sh"; keel_config "$T/config"; keel_git_config "$T/git"   # keel landing --mark commits
python3 - "$B/keel" "$T" <<'PY'
import importlib.machinery, os, subprocess, sys
from pathlib import Path
k = importlib.machinery.SourceFileLoader("keel_landing", sys.argv[1]).load_module()
doc = Path(sys.argv[2]) / "digest.md"
count = 0
def check(value, label):
    global count
    assert value, label
    count += 1
    print("  ok   " + label)
def text(title, head="# Example — build digest"):
    return head + "\n\n- **D1 — " + title + ".**\n  - A — one\n  - B — two\n  Reversible: yes\n  ➤ Recommended: A\n  ➤ Answer:\n"
for title in ("Land this branch", "Launch it", "Finish this run", "Should we merge this build"):
    doc.write_text(text(title))
    r = subprocess.run([sys.argv[1], "lint", str(doc)], capture_output=True, text=True)
    check(r.returncode == 1 and "landing this build is the hand-over's work" in r.stdout, "lint refuses: " + title)
for title in ("Launch the product", "Finish the migration", "Land another-branch"):
    check(not k.lint(text(title))[0], "keeps a real decision: " + title)
check(not k.lint(text("Land this branch", "# Example — design"))[0], "attended design lint unchanged")
check(not k.lint(text("Ship it", "# Billing — build plan"))[0], "a '— build plan' heading is no build digest")
check(not k.lint(text("Land this branch", "# Billing — build plan"))[0], "an attended doc that is no build digest keeps its rules")
check(not k.landing_subject("Launch beacon (A now / B after review)", "claude/h/2026-11-04-beacon", implicit=False),
      "a product named like the branch topic, launched in a design doc, stays a decision")
check(not k.landing_subject("Merge the branch (A squash / B rebase)", "claude/h/2026-11-04-ci", implicit=False),
      "a generic 'the branch' outside a build digest is a merge-strategy decision")
check(k.landing_subject("Land ci (A now / B hold)", "claude/h/2026-11-04-ci", implicit=False), "landing the branch's own topic counts in any doc")
os.environ.update(DISPATCH_BRIEF="fixture", REGATTA_UNATTENDED="dispatch")
check(k.lint(text("Land this branch", "# Example"))[0], "dispatch marker catches a build with no digest heading")
check(not k.lint(text("Ship it", "# Product — design"))[0], "a dispatched design's product launch question stands")
os.environ.pop("DISPATCH_BRIEF")
check(not k.landing_subject("Launch it (a public release to customers)", "claude/x/2026-11-05-demo"),
      "a parenthesised qualifier is no option list: the launch stays a product decision")
check(k.landing_subject("Land demo (A land now / B hold)", "claude/x/2026-11-05-demo"), "an (A … / B …) option list is stripped")
print("landing lint: %d checks, all passed" % count)

# Feedback intake belongs to its branch, including an in-flight apply and a landing in another worktree.
import json
repo = Path(sys.argv[2]) / "feedback"
g = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(repo)]
subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
subprocess.run(g + ["commit", "-q", "--allow-empty", "-m", "init"], check=True)
branch = "claude/test/feedback"
subprocess.run(g + ["checkout", "-q", "-b", branch], check=True)
pending = repo / ".git/claude/pending-answers.jsonl"
pending.parent.mkdir()
pending.write_text(json.dumps({"item": "D1", "line": "B"}) + "\n")
check(not k.landing_feedback(repo), "ordinary pending answers do not add a feedback landing hold")
pending.write_text(json.dumps({"kind": "feedback", "branch": branch, "rel": "docs/d.md", "event": "feedback-event"}) + "\n")
check(bool(k.landing_feedback(repo)), "pending board feedback holds landing")
check(all("/bin/ask apply in " in l and " run bin/ask" not in l for l in k.landing_feedback(repo)),
      "the hold names helm's ask by its module path, never a worktree's bin/ask")
inflight = pending.with_name("pending-answers.batch-123")
pending.rename(inflight)
check(bool(k.landing_feedback(repo)), "an in-flight ask apply keeps the landing hold")
subprocess.run(g + ["checkout", "-q", "main"], check=True)
check(not k.landing_feedback(repo), "feedback on a different branch does not hold main")
wt = Path(sys.argv[2]) / "feedback-landing"
subprocess.run(g + ["worktree", "add", "-q", str(wt), branch], check=True)
check(bool(k.landing_feedback(wt)), "a landing in another worktree still sees the branch's intake")
subprocess.run(g + ["-C", str(wt), "commit", "-q", "--allow-empty", "-m", "feedback\n\nBoard-Event: feedback-event-long"], check=True)
check(bool(k.landing_feedback(wt)), "a longer event id never releases another event's hold")
subprocess.run(g + ["-C", str(wt), "commit", "-q", "--allow-empty", "-m", "feedback\n\nBoard-Event: feedback-event"], check=True)
check(not k.landing_feedback(wt), "a committed event releases an abandoned batch's hold without a canonical file")
inflight.write_text(json.dumps({"kind": "feedback", "branch": branch, "rel": "docs/d.md", "event": "origin-event"}) + "\n")
check(bool(k.landing_feedback(wt)), "an abandoned uncommitted event still holds")
tip = subprocess.check_output(g + ["-C", str(wt), "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "feedback\n\nBoard-Event: origin-event"], text=True).strip()
subprocess.run(g + ["update-ref", "refs/remotes/origin/" + branch, tip], check=True)
check(not k.landing_feedback(wt), "origin's cached committed event also releases the abandoned hold, without fetching")
inflight.unlink()
check(not k.landing_feedback(wt), "committed intake releases the landing hold")
# a registered sibling whose folder lost its .git (git lists it prunable) fails no branch's landing (the landing
# review: three such trees on a Mac made `keel landing` exit 1 for every branch)
broken = Path(sys.argv[2]) / "feedback-broken"
subprocess.run(g + ["worktree", "add", "-q", "-b", "claude/test/broken", str(broken)], check=True)
(broken / ".git").unlink()
check(k.landing_feedback(wt) == [], "a sibling tree with no .git adds no hold and raises nothing")
# this branch's row in a tree now on main, beside a torn line: held, named in the landing's own tree (whose apply takes
# it: helm's adopt_feedback), the torn line hiding nothing (round 2's review)
pending.write_text('{"kind": "feedb\n' + json.dumps({"kind": "feedback", "branch": branch, "rel": "docs/d.md",
                                                      "event": "sibling-event"}) + "\n")
held = k.landing_feedback(wt)
check(len(held) == 1 and Path(held[0].rsplit(" in ", 1)[-1]).resolve() == wt.resolve(),
      "a sibling's row of this branch names the landing's own tree")
main_held = k.landing_feedback(repo)
check(len(main_held) == 1 and main_held[0].startswith("pending intake unreadable: ")
      and Path(main_held[0].split(": ", 1)[1]).resolve() == repo.resolve(),
      "main, whose own tree holds the torn line, holds on it once, and takes no other branch's row")
pending.unlink()
# each tree's git dir is read from its .git, no git spawned per tree (the fix round's review: 6-29 s over 589 trees)
check(k.tree_git_dir(repo) == repo / ".git", "a primary's git dir is its .git folder")
real = subprocess.check_output(g + ["-C", str(wt), "rev-parse", "--absolute-git-dir"], text=True).strip()
check(k.tree_git_dir(wt).resolve() == Path(real).resolve(), "a linked worktree's git dir is the one git reads")
rel_wt = Path(sys.argv[2]) / "feedback-rel"
rel_wt.mkdir()
(rel_wt / ".git").write_text("gitdir: ../feedback/.git\n")
check(k.tree_git_dir(rel_wt) == rel_wt / "../feedback/.git", "a relative gitdir line reads against its worktree")
(rel_wt / ".git").write_text("gitdir: ../nowhere\n")
check(k.tree_git_dir(rel_wt) is None, "a gitdir naming no folder reads None: the caller asks git")
PY

echo "not met, on the record: keel parse reads it, lint names it, landing refuses a must (keel-requirements S6, D2-B)"
n=0
ok() { if [ "$1" = "$2" ]; then echo "  ok   $3"; n=$((n+1)); else echo "  FAIL $3: expected [$2] got [$1]"; exit 1; fi; }
L="$T/nm"; git init -q -b main "$L"
lg() { git -c user.name=t -c user.email=t@t -C "$L" "$@"; }
mkdir -p "$L/docs/handoff"
cat > "$L/docs/course.md" <<'EOF'
# C (design, 2026-11-23)

## Requirements — what is built

- **R1 · must** — A must.
- **R2 · should** — A should.
- **R3 · could** — A could.

## Action plan — the steps

- **S1 — one** · session `worker` · after: — · meets: R1, R2 · status: not started
  - A part.
  - not met: R2, R3 — it broke R1's size window,
    so a later step owes it

  - not met: **R3** – said twice
  ```
  - not met: R1 — in a fence, no sub-bullet
  ```
- **S2 — two** · session `worker` · after: S1 · meets: R1 · status: not started
- not met: R1 — at the margin: no step's
EOF
steps() { "$B/keel" parse "$L/docs/course.md" | python3 -c 'import json, sys
for s in json.load(sys.stdin)["steps"]:
    print(s["id"], "; ".join("%s=%s" % (x["id"], x["why"]) for x in s["not_met"]) or "-")'; }
ok "$(steps)" "S1 R2=it broke R1's size window, so a later step owes it; R3=it broke R1's size window, so a later step owes it; R3=said twice
S2 -" "parse: each not met per step and id, read to the item's end, its wrapped why joined; never in a fence or at the margin"
ok "$("$B/keel" parse "$L/docs/course.md" | python3 -c 'import json, sys
print(" ".join("%s:%s" % (r["id"], ",".join(x["step"] for x in r["not_met_by"]) or "-") for r in json.load(sys.stdin)["requirements"]))')" \
  "R1:- R2:S1 R3:S1,S1" "parse: each requirement names the steps that did not meet it, once a reason"
ok "$("$B/keel" lint "$L/docs/course.md" > /dev/null; echo $?)" "0" "lint: a should and a could not met are a builder's right"
printf '%s\n' '' '- **S3 — three** · session `worker` · after: — · meets: R1 · status: not started' '  - not met: R1 — out of time' '  - not met: R7 — typo' >> "$L/docs/course.md"
"$B/keel" lint "$L/docs/course.md" > "$T/nm-lint.out" || true
ok "$(grep -c 'S3: not met: names R7, which the doc does not define' "$T/nm-lint.out")" "1" "lint: a not met id the doc lacks is an error, as in meets:"
ok "$(grep -c 'S3: names R1, a must, not met — a must is never dropped' "$T/nm-lint.out")" "1" "lint: a must named not met is a warning"
printf '%s\n' '  - not met: — the id left out' >> "$L/docs/course.md"
"$B/keel" lint "$L/docs/course.md" > "$T/nm-lint2.out" || true
ok "$(grep -c "S3: not met: names '(no id)', which is no R or G id" "$T/nm-lint2.out")" "1" "lint: a not met that names no id is an error, never dropped unread"
ok "$(grep -c "S3: names (no id), a must" "$T/nm-lint2.out")" "0" "…and never also warned of as a must"
python3 -c 'import sys; p = sys.argv[1]; l = open(p).read().split("\n"); open(p, "w").write("\n".join(l[:-2]) + "\n")' "$L/docs/course.md"
python3 -c 'import sys; p = sys.argv[1]; l = open(p).read().split("\n"); open(p, "w").write("\n".join(l[:-5]) + "\n")' "$L/docs/course.md"   # S3 off (head -n -N is GNU's)
lg add -A; lg commit -qm base
lg checkout -q -b claude/nm
printf 'Task: build S1\nSteps: S1 of docs/course.md\n' > "$L/docs/handoff/2026-11-23-nm.md"; lg add -A; lg commit -qm brief
"$B/keel" step "$L/docs/course.md" S1 done --branch claude/nm > /dev/null; lg commit -qam "S1 done"
ok "$("$B/keel" landing "$L"; echo "rc=$?")" "landing: no brief on this branch names an open step
rc=0" "landing: a done step that cut a should and a could lands"
python3 - "$L/docs/course.md" <<'PY'
import sys
p = sys.argv[1]; t = open(p).read()
open(p, "w").write(t.replace("  - not met: **R3** – said twice", "  - not met: R1 — no time left\n  - not met: R3 — said twice"))
PY
lg commit -qam "S1 cut a must"
rc=0; "$B/keel" landing "$L" > "$T/nm-land.out" || rc=$?
ok "$rc" "1" "landing: a done step that names a must not met — refused"
ok "$(head -1 "$T/nm-land.out")" "must not met: docs/handoff/2026-11-23-nm.md names docs/course.md S1, done, which names R1 not met — no time left" \
  "…naming the brief, the step, the must and its reason"
ok "$(grep -c 'a must is never dropped (keel-requirements D2-B)' "$T/nm-land.out")" "1" "…and saying why, nothing written"
ok "$(lg status --porcelain)" "" "…and writes nothing"
"$B/keel" step "$L/docs/course.md" S1 wip > /dev/null; lg commit -qam "S1 back"
rc=0; "$B/keel" landing "$L" > "$T/nm-land2.out" || rc=$?
ok "$rc $(grep -c '^must not met' "$T/nm-land2.out") $(grep -c '^open step' "$T/nm-land2.out")" "1 0 1" "landing: set back, it is an open step, no longer a cut"
"$B/keel" step "$L/docs/course.md" S1 superseded --note "by S2" > /dev/null; lg commit -qam "S1 superseded"
ok "$("$B/keel" landing "$L" > /dev/null; echo $?)" "0" "landing: a superseded step's cut is no refusal"
"$B/keel" step "$L/docs/course.md" S1 done --branch claude/nm > /dev/null
python3 - "$L/docs/course.md" <<'PY'
import sys
p = sys.argv[1]; t = open(p).read()
t = t.replace("  - not met: R1 — no time left\n", "  - not met: R1–R2 — out of room\n  - not met: R1 — said again\n")
open(p, "w").write(t)
PY
lg commit -qam "S1 cuts a range holding the must, twice"
rc=0; "$B/keel" landing "$L" > "$T/nm-land3.out" || rc=$?
ok "$rc $(grep -c '^must not met' "$T/nm-land3.out")" "1 1" "landing: a must inside an en-dash range is read and refused, once though named twice"
ok "$(grep -o 'names R1 not met — .*' "$T/nm-land3.out")" "names R1 not met — out of room; said again" "…its reasons joined"
ok "$(grep -c '1 must named not met' "$T/nm-land3.out")" "1" "…counted once"
python3 -c 'import sys; p = sys.argv[1]; t = open(p).read(); open(p, "w").write(t.replace("  - not met: R1–R2 — out of room\n  - not met: R1 — said again\n", "  - not met: R4: out of time\n"))' "$L/docs/course.md"
lg commit -qam "S1 cuts an id keel cannot read"
rc=0; "$B/keel" landing "$L" > "$T/nm-land4.out" || rc=$?
ok "$rc $(grep -c "^must not met: .* names R4: out of time not met — a not met keel cannot read" "$T/nm-land4.out")" "1 1" \
  "landing: a done step's not met whose id does not read is refused, never read as no must (S6's finish review)"
python3 -c 'import sys; p = sys.argv[1]; t = open(p).read(); open(p, "w").write(t.replace("  - not met: R4: out of time\n", "  - not met: R2 — the should, written twice\n").replace("- **R2 · should** — A should.\n", "- **R2 · should** — A should.\n- **R2 · must** — Written again as a must.\n"))' "$L/docs/course.md"
lg commit -qam "R2 written twice, once a must"
rc=0; "$B/keel" landing "$L" > "$T/nm-land5.out" || rc=$?
ok "$rc $(grep -c '^must not met: .* names R2 not met' "$T/nm-land5.out")" "1 1" "landing: an id written twice is a must when any of its lines says must"

echo "keel landing --mark parks a step that names a must not met, never marks it (S6)"
M="$T/nm-mark"; git init -q -b main "$M"
mg() { git -c user.name=t -c user.email=t@t -C "$M" "$@"; }
mkdir -p "$M/docs/handoff"
printf '%s\n' '# C' '' '## Requirements' '' '- **R1 · must** — A must.' '' '## Action plan' '' \
  '- **S1 — one** · session `worker` · after: — · meets: R1 · status: not started' '  - not met: R1 — parked: out of time' > "$M/docs/course.md"
mg add -A; mg commit -qm base
mg checkout -q -b claude/m
printf 'Task: build S1\nSteps: S1 of docs/course.md\n' > "$M/docs/handoff/2026-11-23-m.md"; mg add -A; mg commit -qm "Seed: the brief"
printf 'x = 1\n' > "$M/tool.py"; mg add -A; mg commit -qm "the work"
# build-review's stand-in checks the call the real tool takes (`ended <worktree>`), and answers a clean end at the tip
stub() {
  printf '%s\n' '#!/bin/sh' '[ "$1" = ended ] && [ $# -eq 2 ] && [ -d "$2" ] || { echo "build-review: bad call: $*" >&2; exit 2; }' \
    "printf '%s\\n' '{\"branch\": \"claude/m\", \"project\": \"nm-mark\", \"session\": \"s\", \"outcome\": \"clean\", \"tip\": \"$(mg rev-parse HEAD)\", \"ended\": 1}'" > "$T/br-stub"
  chmod +x "$T/br-stub"
}
stub
mk() { (cd "$M" && KEEL_BUILD_REVIEW="$T/br-stub" MEMO_NOW=2026-11-23T12:00:00Z "$B/keel" landing --mark "$@"); }
before=$(mg rev-parse HEAD)
rc=0; mk --dry-run > "$T/nm-mk0.out" || rc=$?
ok "$rc" "1" "mark --dry-run: a step naming a must not met would not be marked — exits 1"
before=$(mg rev-parse HEAD)
rc=0; mk > "$T/nm-mk1.out" || rc=$?
ok "$rc" "1" "mark: the step stays — refused"
ok "$(grep -c 'left: docs/course.md S1 — it names R1, a must, not met (D2-B): parked, never marked' "$T/nm-mk1.out")" "1" "…saying it is parked"
ok "$(mg rev-parse HEAD) $(mg status --porcelain)" "$before " "…and writes nothing"
python3 -c 'import sys; p = sys.argv[1]; t = open(p).read(); open(p, "w").write(t.replace("  - not met: R1 — parked: out of time\n", ""))' "$M/docs/course.md"
mg commit -qam "the must built after all"; stub
rc=0; mk > "$T/nm-mk2.out" || rc=$?
ok "$rc $(grep -c '^marked: docs/course.md S1' "$T/nm-mk2.out")" "0 1" "mark: without the cut, the same step is marked (the case's control)"
printf '%s\n' '- **S2 — two** · session `worker` · after: — · status: not started' \
  '- **S3 — three** · session `worker` · after: — · meets: R1 · status: done 2026-11-23 claude/m' '  - not met: R1 — cut by the done one' >> "$M/docs/course.md"
printf 'Task: build S2 and S3\nSteps: S2, S3 of docs/course.md\n' > "$M/docs/handoff/2026-11-23-m3.md"; mg add -A; mg commit -qm "S3 done, cutting the must"; stub
rc=0; mk --dry-run > "$T/nm-mk3.out" || rc=$?
ok "$rc $(grep -c '^must not met: .* S3, done, which names R1' "$T/nm-mk3.out") $(grep -c '^left: docs/course.md S2' "$T/nm-mk3.out")" "1 1 1" \
  "mark --dry-run: a done step's must cut is printed beside a step left, never hidden by it"

echo "keel parse: a component's not_met_by reads its own steps and the entry's <slug> R<n>, never the entry's own ids (S6)"
S="$T/nm-set"; mkdir -p "$S"
printf '%s\n' '# Topic (entry doc, 2026-11-23)' '' 'Parts: [comp](topic-comp-2026-11-23.md)' '' '## Requirements' '' '- **R2 · could** — The entry own.' '' '## Action plan' '' \
  '- **S1 — one** · session `worker` · after: — · meets: R2, comp R2 · status: done 2026-11-23 claude/x' \
  '  - not met: R2 — the entry own could' '  - not met: comp R2 — the component could' > "$S/topic-2026-11-23.md"
printf '%s\n' '# Comp (component doc, 2026-11-23)' '' 'Status: building — 0 of 0 decisions answered · built by entry S1 (1 of 1 done) · handed over 2026-11-23' '' \
  '## Requirements' '' '- **R2 · could** — The component one.' > "$S/topic-comp-2026-11-23.md"
ok "$("$B/keel" parse "$S/topic-comp-2026-11-23.md" | python3 -c 'import json, sys
print(" ".join("%s:%s" % (r["id"], ",".join("%s=%s" % (x["step"], x["why"]) for x in r["not_met_by"]) or "-") for r in json.load(sys.stdin)["requirements"]))')" \
  "R2:entry S1=the component could" "parse: the component's R2 is named by the entry's S1 once, the entry's own R2 not at all"

python3 -c 'import sys; p = sys.argv[1]; t = open(p).read(); open(p, "w").write(t.replace("R2 · could** — The component one", "R2 · must** — The component one"))' "$S/topic-comp-2026-11-23.md"
"$B/keel" lint "$S/topic-2026-11-23.md" > "$T/nm-setlint.out" || true
ok "$(grep -c 'S1: names comp R2, a must, not met' "$T/nm-setlint.out")" "1" "lint: an entry's step naming a component's must not met warns, as landing refuses it"
python3 -c 'import sys; p = sys.argv[1]; t = open(p).read(); open(p, "w").write(t.replace("- **R2 · must** — The component one.\n", "- **R2 · must** — The component one.\n- **R2 · could** — Written again, a could.\n"))' "$S/topic-comp-2026-11-23.md"
"$B/keel" lint "$S/topic-2026-11-23.md" > "$T/nm-setlint2.out" || true
ok "$(grep -c 'S1: names comp R2, a must, not met' "$T/nm-setlint2.out")" "1" "…and a component's id written twice, must then could, is still a must (S6's finish review)"

echo "keel parse reads a step's not met where its card ends it (S6's review round 2)"
X="$T/nm-extent.md"
printf '%s\n' '# X' '' '## Requirements' '' '- **R1 · must** — A must.' '- **R2 · could** — A could.' '' '## Action plan' '' \
  '- **S1 — lazy** · session `worker` · after: — · meets: R1 · status: done 2026-11-23 claude/x' \
  '  - A part that wraps' 'lazily at the margin.' '  - not met: R1 — after a lazy line' \
  '- **S2 — wrapped** · session `worker` · after: — · meets: R2 · status: not started' '  - not met: R2 — the reason wraps' '  at the bullet own indent' \
  '- **S3 — fenced** · session `worker` · after: — · meets: R2 · status: not started' '  - A part.' '' '```' 'an example' '```' \
  '  - not met: R2 — after a margin fence' > "$X"
ok "$("$B/keel" parse "$X" | python3 -c 'import json, sys
for s in json.load(sys.stdin)["steps"]:
    print(s["id"], "; ".join("%s=%s" % (x["id"], x["why"]) for x in s["not_met"]) or "-")')" "S1 R1=after a lazy line
S2 R2=the reason wraps at the bullet own indent
S3 -" "parse: past a lazy line as the card reads it; never past a margin fence the card ends at; a why at its bullet's indent joined"
"$B/keel" build "$X" -o "$T/nm-extent.html" > /dev/null 2>&1
ok "$(grep -c '<li class="kp-nm"' "$T/nm-extent.html")" "2" "…and the card marks exactly those two"

echo "keel landing judges a repeated step id's last line, as its open-step check does (S6's review round 2)"
R="$T/nm-dup"; git init -q -b main "$R"
rg_() { git -C "$R" "$@"; }
mkdir -p "$R/docs/handoff"
printf '%s\n' '# C' '' '## Requirements' '' '- **R1 · must** — A must.' '' '## Action plan' '' \
  '- **S3 — first** · session `worker` · after: — · meets: R1 · status: not started' \
  '- **S3 — again** · session `worker` · after: — · meets: R1 · status: done 2026-11-23 claude/d' '  - not met: R1 — cut' > "$R/docs/course.md"
rg_ add -A; rg_ commit -qm base; rg_ checkout -q -b claude/d
printf 'Task: build S3\nSteps: S3 of docs/course.md\n' > "$R/docs/handoff/2026-11-23-d.md"; rg_ add -A; rg_ commit -qm brief
rc=0; "$B/keel" landing "$R" > "$T/nm-dup.out" || rc=$?
ok "$rc $(grep -c '^must not met: .* S3, done, which names R1' "$T/nm-dup.out")" "1 1" "landing: the done duplicate that cuts a must is refused"
echo "keel priority: the highest owner-set Priority: among the docs a branch carries (course-priority S2)"
P="$T/prio"; git init -q -b main "$P"
pg() { git -C "$P" "$@"; }
pdoc() { printf '# %s\n\nStatus: proposed\n%s\n\n## Decisions\n\nPriority: force\n' "$1" "$2" > "$P/docs/$1.md"; }   # the last line is no header's
pcommit() { pg add -A; pg commit -qm "$1"; }
prio() { rc=0; out="$("$B/keel" priority "$P" "$1" 2> "$T/prio.err")" || rc=$?; echo "$rc:$out"; }
mkdir -p "$P/docs/handoff"; pdoc onmain "Verdict: firm"; pcommit base
pdoc onmain "Priority: high"; pcommit "Update onmain.md"
pg checkout -q -b claude/p; pdoc a "Verdict: firm"; pcommit "a doc with no line"
ok "$(prio claude/p)" "0:" "no header line: nothing (a line under a ## is none, and a doc only main changed is not the branch's)"
pdoc a "Priority: low"; pcommit "Update a.md"
ok "$(prio claude/p)" "0:low" "an owner's commit of the line"
pdoc b "Priority: High"; pcommit "Update b.md"
ok "$(prio claude/p)" "0:high" "the maximum over two docs"
pdoc c "Priority: force"; pcommit "$(printf 'wip\n\nCo-Authored-By: Claude')"
ok "$(prio claude/p)" "0:high" "a line an agent's commit set is no line, and hides no owner's word in another doc"
pdoc b "Priority: normal"; pdoc a "Verdict: firm"; pcommit "Update docs"
ok "$(prio claude/p)" "0:" "set back to normal, or taken out: nothing"
pg checkout -q -b claude/q main
printf 'Task: build S1\nSteps: S1 of docs/onmain.md\n' > "$P/docs/handoff/2026-12-22-q.md"; pcommit "$(printf 'Seed\n\nMarked-By: suite')"
ok "$(prio claude/q)" "0:high" "a doc the branch's brief names in Steps:, which only main changed"
printf 'Priority: force\nTask: build S1\nSteps: S1 of docs/onmain.md\n' > "$P/docs/handoff/2026-12-22-q.md"; pcommit "Seed: the next stage (pickup next)"
ok "$(prio claude/q)" "0:high" "a brief's own line counts for nothing: a session's prompt is committed as one, with no trailer"
pg checkout -q -b claude/s main; pdoc e "Priority: low"; pcommit "Update e.md"
pdoc e "$(printf 'Priority: force\nPriority: low')"; pcommit "$(printf 'wip\n\nCo-Authored-By: Claude')"
ok "$(prio claude/s)" "0:low" "an agent's line above the owner's hides nothing"
pdoc h "Priority: force"; pcommit "$(printf 'Answer: docs/h.md D1 relayed from this session\n\nAsk-Answered: docs/h.md#D1')"
ok "$(prio claude/s)" "0:low" "a relayed answer's commit sets no line: it takes a session's own edit of the doc along, with no trailer"
printf 'caf\351\nPriority: high\n' > "$P/docs/f.md"; printf 'caf\351\n' > "$P/docs/g.md"; pcommit "Latin-1 docs"
ok "$(prio claude/s)" "0:high" "a doc that is no UTF-8 is read, and stops no other's read"
pg checkout -q --detach main; pdoc d "Priority: low"; pcommit "Update d.md"; pg update-ref refs/remotes/origin/claude/r HEAD
ok "$(prio claude/r)" "0:low" "a branch only origin holds"
pg update-ref refs/heads/claude/r main
ok "$(prio claude/r)" "0:low" "…and one whose local copy lacks origin's commits (an owner's GitHub edit)"
Q="$T/prio-root"; git init -q -b main "$Q"; mkdir "$Q/docs"; printf '# T\nPriority: high\n\nx\n' > "$Q/docs/a.md"; git -C "$Q" add -A; git -C "$Q" commit -qm "Create a.md"
git -C "$Q" checkout -q -b claude/t; echo y >> "$Q/docs/a.md"; git -C "$Q" commit -qam more
ok "$("$B/keel" priority "$Q" claude/t)" "high" "a line the repo's first commit set is believed"
git clone -q --depth 1 --branch claude/t "file://$Q" "$T/prio-shallow"; git -C "$T/prio-shallow" update-ref refs/heads/main HEAD
echo z >> "$T/prio-shallow/docs/a.md"; git -C "$T/prio-shallow" commit -qam more
ok "$("$B/keel" priority "$T/prio-shallow" claude/t)" "" "…but not one a shallow clone's edge is blamed for"
# course-priority-steps-s3-redo S3: an owner's Save the lookout seeded beside a brief stands in for its doc's line at the
# build's put. Each commit and Save is dated by its second; the seed's commit comes last, as a real one's does
vcommit() { GIT_COMMITTER_DATE="2026-01-01T00:00:$1+0000" pcommit "$2"; }
vline() { pg checkout -q -B claude/v "$V0"; pdoc v "$1"; vcommit 05 "$2"; }   # the doc's line, set at second 5
seeded() {   # seeded WORD SECOND SHA [VIEWER]: a seed off claude/v with that Save, its page at SHA, beside the brief
  pg checkout -q -B claude/v-r1 claude/v; mkdir -p "$P/docs/handoff"; echo 'Task: act on the answer' > "$P/docs/handoff/2026-01-01-v.md"
  printf '{"rel": "docs/v.md", "applied": {}, "saves": [{"seq": 1, "at": "2026-01-01T00:00:%sZ", "from": "%s", "data": {"items": {"D1": "A"}, "priority": "%s", "sha": "%s"}}]}' \
    "$2" "${4:-}" "$1" "$(pg rev-parse "$3")" > "$P/docs/handoff/2026-01-01-v.save"
  vcommit 30 "$(printf 'Seed: v-r1\n\nSeeded-By: demo/shell on laptop\n\nCo-Authored-By: Claude')"
}
agent="$(printf 'wip\n\nCo-Authored-By: Claude')"
pg checkout -q -B claude/v main; pdoc v "Verdict: firm"; vcommit 02 "Create v.md"; V0=$(pg rev-parse HEAD)
seeded high 10 claude/v; ok "$(prio claude/v-r1)" "0:high" "a seeded Save's high, on a doc with no line"
seeded force 10 claude/v; echo z > "$P/x"; vcommit 40 "$(printf 'Update v.md\n\nSaved-By: owner\nTaken-By: keel sheep pull --plumb')"
ok "$(prio claude/v-r1)" "0:" "…until the run's take-in, keel's own commit, which may hold a newer Save"
vline "Priority: high" "Update v.md"
seeded low 10 claude/v; ok "$(prio claude/v-r1)" "0:low" "…its low over the owner's older high"
seeded normal 10 claude/v; ok "$(prio claude/v-r1)" "0:" "…and its normal"
seeded force 10 claude/v; echo x > "$P/x"; vcommit 40 "Update x"
echo w > "$P/x"; vcommit 40 "$(printf 'Keel: v.md\n\nTaken-By: keel serve')"
ok "$(prio claude/v-r1)" "0:force" "…and it holds past an owner's own commits on the seed, on GitHub or by keel serve, which start no run"
pg commit -q --allow-empty -m "caf$(printf '\303\251')"; pg config i18n.logOutputEncoding ISO-8859-1
ok "$(prio claude/v-r1)" "1:" "…a log git answers in no UTF-8 is a failed read, never the doc's own line"; pg config --unset i18n.logOutputEncoding
echo y > "$P/x"; vcommit 41 "$agent"
ok "$(prio claude/v-r1)" "0:high" "a seed whose run has started: the doc's own line, as the run takes the Save in"
echo '{' > "$P/docs/handoff/2026-01-01-w.save"; python3 -c 'print("[" * 200000)' > "$P/docs/handoff/2026-01-01-u.save"; printf '{"rel": "\351"}' > "$P/docs/handoff/2026-01-01-t.save"
for b in t u w; do echo 'Task: w' > "$P/docs/handoff/2026-01-01-$b.md"; done
vcommit 41 "$(printf 'Seed: w\n\nSeeded-By: demo/shell on laptop')"
ok "$(prio claude/v-r1)" "0:high" "a .save that does not read, one nested too deep or in no UTF-8 included, stops nothing"
mkdir -p "$(cfg_own keel)"; echo owner > "$(cfg_own keel/owner-viewers)"
seeded force 10 claude/v guest; ok "$(prio claude/v-r1)" "0:high" "a collaborator's seeded Save sets no word"
rm "$(cfg_own keel/owner-viewers)"
vline "Priority: low" "Update v.md"
seeded high 03 "$V0"; ok "$(prio claude/v-r1)" "0:low" "a seeded high older than the owner's low"
vline "Priority: force" "$agent"
seeded low 10 claude/v; ok "$(prio claude/v-r1)" "0:low" "a seeded low over an agent's line"
mkdir "$T/shim"; printf '#!/bin/sh\ncase " $* " in *"$NO_GIT"*) exit 128;; esac\nexec "%s" "$@"\n' "$(command -v git)" > "$T/shim/git"; chmod +x "$T/shim/git"
for no in " --ancestry-path " "v.save " "v-r1:docs/handoff/2026-01-01-v.save " " --diff-filter=A " " --format=%P"; do
  ok "$(NO_GIT="$no" PATH="$T/shim:$PATH" prio claude/v-r1)" "1:" "a git that does not answer (${no# }): a failed read, never the doc's own line"
done
ok "$(python3 - "$B/keel" <<'EOF'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("keel_seed", sys.argv[1]); k = importlib.util.module_from_spec(importlib.util.spec_from_loader("keel_seed", ld)); ld.exec_module(k)
k._config_lines = lambda key: ["Owner"] if key == k.OWNER_VIEWERS_KEY else []
own, guest, bad = [dict(seq=n, data=dict(items=dict(D1="A"), priority="high"), **{"from": who}) for n, who in enumerate(("owner", "guest", "owner"))]
for team in (True, False):
    out = k.seed_saves([own, guest, bad], team, [(bad, "D1 appears twice")])
    print([x["data"].get("priority") for x in out], all(x["data"]["items"] for x in out), guest["data"]["priority"], end=" ")
def deep(text): raise RecursionError
k.seed_save_rel, k.json = (lambda *a, **kw: "["), type("J", (), {"loads": staticmethod(deep)})
print(k.seeded_priorities("", "", ""))
EOF
)" "['high', None, None] True high ['high', 'high', None] True high {}" \
  "a seed's .save: a Team page's other viewer, and a Save the fold refused, keep their words and lose their priority; one nested too deep to read is no word"
ok "$(python3 - "$B/keel" <<'EOF'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("keel_fence", sys.argv[1]); k = importlib.util.module_from_spec(importlib.util.spec_from_loader("keel_fence", ld)); ld.exec_module(k)
for torn in (4, 3, 2, 1):   # the read, of the three in order, from which the registry is torn
    n = [0]
    def read(): n[0] += 1; return n[0] >= torn
    k.fence_unread, k.team_read = (lambda *a: "torn" if read() else None), (lambda *a: read())
    print(k.team_read_sure(None, None, "k"), end=" ")
EOF
)" "(False, None) (False, 'torn') (True, 'torn') (True, 'torn') " \
  "a scope fence that tears while the page's kind is read is told, by the ask after it"
ok "$(prio claude/none)" "1:" "a branch that does not resolve: a failed read, never none"
echo "not met, keel priority: $n checks, all passed"
python3 "$B/../tests/stop_docs.py" "$B/keel" "$T"
python3 "$B/../tests/steps_doc.py" "$B/keel" "$T"
# wharf-runs' check_ci (last_case) reads this header in a cut job's log, to name where the job was: reword both together
grep -qF 'echo "== $(basename "$f") (cut short)"' "$B/../tests/check.sh" || { echo "FAIL check.sh's trap no longer prints \`== <part> (cut short)\`, which check_ci's PART_RE reads"; exit 1; }
echo "  ok   a cut suite's parts are headed as check_ci reads them"
