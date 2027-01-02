#!/usr/bin/env bash
# helm-ui S8 (docs/helm-board-ux-2026-10-26.md): keel's decision component — decision_html(item, ctx), decision_css(),
# decision_js() — and the Course page drawn through it. Static: one item rendered by the seam and by the page is the
# same markup (the entry's "two renderers drift" check), the tiers, the flag, the hidden answer box Save reads. In
# headless Chrome (a Mac, as keel.sh's browser cases): a case per key, per exclusive pick, the Accept-all guard of
# actions D1 (the owner's C) and the mode switch. Scratch paths only.
#   bash modules/keel/tests/decision.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
T=$(mktemp -d); O=$(mktemp -d); trap 'rm -rf "$T" "$O"' EXIT
. "$(dirname "$0")/config.sh"; keel_config "$T/config"; keel_git_config "$T/git-config"
B="$(cd "$(dirname "$0")/../bin" && pwd)"; U="$(cd "$B/../ui" && pwd)"
export MEMO_STATE_DIR="$T/state" KEEL_CACHE_DIR="$T/keel-cache" KEEL_MERMAID_FETCH=0 MEMO_SHEEP_BIN="" MEMO_SHEEP_STATE="$T/sheep"
unset KEEL_UI_DIR
fails=0
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

cat > "$T/doc.md" <<'EOF'
# A sample design

## Decisions

- **D1 — Where the drainer runs**
  - A — on every host that runs the queue's sweep, after a ten-minute grace
  - B — on the host that holds the worktree, at once
  - C — on GitHub, in an Actions job that commits for the owner

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

- **D2 — The old answers file**
  - A — keep it
  - B — rewrite it
  - C — leave it
  - D — move it

  Reversible: no

  ➤ Recommended: B

  ➤ Answer:

- **D3 — Who pays the hosting**
  - A — a subscription at $20 a month
  - B — the free tier

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

- **D4 — When the grace ends**
  - A — ten minutes
  - B — an hour

  Reversible: yes

  ➤ Recommended: A if the probe shows under 3 s, else B

  ➤ Answer:

- **D5 — The receipt's words**
  - A — sent, drained, committed, pushed
  - B — one word, pushed or not

  ➤ Recommended: A

  ➤ Answer:
  B — fewer words

## Open feedback
EOF


echo "the seam"
"$B/keel" build "$T/doc.md" -o "$T/page.html" > /dev/null; check "$?" "0" "the page builds"
check "$(python3 - "$B/keel" "$T/doc.md" "$T/page.html" <<'PY'
import re, sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
page = open(sys.argv[3]).read()
lines, items, _ = m.parse(open(sys.argv[2]).read())
same = []
for it in items:
    ctx = {"lines": lines, "anchors": {}, "figs": None, "mermaid": {}, "mmd_missed": 0}
    one = m.decision_html(it, ctx)
    same.append(it["id"] if one in page else it["id"] + "≠")
print(" ".join(same))
PY
)" "D1 D2 D3 D4 D5" "each decision the seam draws alone is the page's own markup, unchanged (two renderers never drift)"
check "$(grep -oE 'id="card-D[0-9]" data-id="D[0-9]" data-item data-shape="new" data-tier="[a-z]+" data-cls="[a-z ]*" data-rec="[A-Z]?"' "$T/page.html" | sed -E 's/.*card-(D[0-9]).*tier="([a-z]+)" data-cls="([a-z ]*)" data-rec="([A-Z]?)"/\1:\2:\3:\4/' | tr '\n' ' ')" \
  "D1:safe::A D2:irreversible::B D3:held:money:A D4:yours:conditional: D5:yours:unmarked:A " "the tiers: safe, irreversible, held (money), the owner's for a condition and an unmarked one; a condition names no letter"
has "$T/page.html" '<button type="button" class="opt rec" data-letter="A"><span class="kcw"><span class="kc">A</span><span class="recflag" role="img" title="recommended" data-art="flag"></span></span>' "the recommended flag beside its letter"
has "$T/page.html" '<span class="tier held" title="held — only yolo would take it; your pick asks for its confirm (money)"><span class="tb" data-buoy="held"></span>held · money</span>' "the tier as a buoy and the words"
has "$T/page.html" '<div class="opts grid" role="group" title="Options for D2" style="--cols:2">' "four short options side by side, two across"
has "$T/page.html" '<textarea id="ans-D1" rows="2" hidden></textarea>' "the hidden answer box Save reads, empty"
check "$(python3 - "$B/keel" "$T/doc.md" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
loader = SourceFileLoader("feedback_merge", sys.argv[1])
m = module_from_spec(spec_from_loader(loader.name, loader))
sys.modules[loader.name] = m
loader.exec_module(m)
text = m.Path(sys.argv[2]).read_text().split("## Open feedback")[0].rstrip() + "\n"
before = [(i["id"], i["answer"], i["recommended"]) for i in m.parse(text)[1]]
for marker in ("", "## Open feedback\n", "**Open feedback.** Anything else\n", "## Feedback from the owner\n"):
    src = text + ("\n" + marker if marker else "")
    out, rep = m.merge(src, {"items": {}, "feedback": "More context.\n\nA new paragraph."}, today="2026-11-24")
    assert rep["feedback"] and not rep["changed"] and not rep["reopened"]
    assert [(i["id"], i["answer"], i["recommended"]) for i in m.parse(out)[1]] == before
    assert out.count("**%s, 2026-11-24:** More context." % m.OWNER) == 1
    assert len(m.feedback_markers(out.splitlines(), m.fenced(out.splitlines()))) == 1
    again, _ = m.merge(out, {"items": {}, "feedback": "Another Save"}, today="2026-11-25")
    assert again.count("## Open feedback") == (0 if marker and not marker.startswith("## Open feedback") else 1)
    assert again.index("More context.") < again.index("Another Save")
print("PASS")
PY2
)" "PASS" "doc-only feedback uses Course merge: one section, owner/date attribution, successive Saves, no answer or reopen"
has "$T/page.html" '<textarea id="free-D5" rows="2" placeholder="In your words — instead of a letter" title="Your answer to D5, in your words">B — fewer words</textarea>' "a worded answer shows in the words row…"
lacks "$T/page.html" 'class="opt pick" data-letter="B"' "…and picks no letter"
has "$T/page.html" '<span>Recommended: A if the probe shows under 3 s, else B <em>— conditional, so no mode takes it</em>' "a conditional pick shown whole, said why no mode takes it"
has "$T/page.html" 'data-act="takecond"' "…and the owner can take it as written (course-priority: \`= recommended\`, the build settles it)"
lacks "$T/page.html" 'data-oneway=' "…at once, a reversible one: no one-way class rides on its card"
cat > "$T/cond_oneway.py" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
loader = SourceFileLoader("cond_oneway", sys.argv[1])
m = module_from_spec(spec_from_loader(loader.name, loader))
sys.modules[loader.name] = m
loader.exec_module(m)
cond = ("# T\n\n## Decisions\n\n- **D1 — Which index?**\n  - A — the new index\n  - B — the old index\n\n  Reversible: %s\n\n"
        "  ➤ Recommended: A if the probe shows no reader, else B\n\n  ➤ Answer:\n")
for rev, want in (("no", "irreversible"), ("yes", "")):
    t_ = cond % rev
    it_ = m.parse(t_)[1][0]
    assert m.decision_tier(it_, t_.split("\n")) == ("yours", "conditional")
    assert m.conditional_oneway(it_, t_.split("\n")) == want, (rev, m.conditional_oneway(it_, t_.split("\n")))
# held class on a Reversible: yes conditional rides as held:<class>
h_ = (cond % "yes").replace("the old index", "the old index, $40 a month")
it_ = m.parse(h_)[1][0]
assert m.conditional_oneway(it_, h_.split("\n")) == "held:money", m.conditional_oneway(it_, h_.split("\n"))
# an unmarked conditional (no Reversible line) reads as unmarked, which R refuses, even where an option names money
u_ = cond.replace("  Reversible: %s\n\n", "").replace("the old index", "the old index, $40 a month")
it_ = m.parse(u_)[1][0]
assert m.decision_tier(it_, u_.split("\n")) == ("yours", "conditional")
assert m.conditional_oneway(it_, u_.split("\n")) == "unmarked", m.conditional_oneway(it_, u_.split("\n"))
# decision_html marks one-way and unmarked conditionals properly
html_no = m.decision_html(m.parse(cond % "no")[1][0], {"lines": (cond % "no").split("\n"), "anchors": {}})
assert 'data-oneway="irreversible"' in html_no and '<div class="confirm irreversible"></div>' in html_no and 'data-act="takecond"' in html_no, html_no
html_un = m.decision_html(it_, {"lines": u_.split("\n"), "anchors": {}})
assert 'data-oneway="unmarked"' in html_un and 'Reversible line is missing' in html_un and 'data-act="takecond"' not in html_un, html_un
print("PASS")
PY2
check "$(python3 "$T/cond_oneway.py" "$B/keel")" "PASS" "course-priority S1: conditional_oneway classifies reversible, irreversible, held, and unmarked conditionals; decision_html wires confirm and refusal"
cat > "$T/priority.py" <<'PY2'
import datetime as dt, os, subprocess, sys, tempfile
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
loader = SourceFileLoader("prio_page", sys.argv[1])
m = module_from_spec(spec_from_loader(loader.name, loader))
sys.modules[loader.name] = m
loader.exec_module(m)
table = "\n\n  | a | b |\n  | --- | --- |\n  | A | x |\n  | B | y%d |"
item = "- **D%d — Which?**\n  - A — one\n  - B — two" + table + "\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n"
doc = "# T\n\nStatus: proposed\n\n## Decisions\n\n" + item % (1, 1) + "\n" + item % (2, 2)
# merge writes the line at the end of the Status paragraph (or under the title), changes it in place, and `normal` gives the doc back
merge = lambda text, word: m.merge(text, {"items": {}, "priority": word})
for head, last in (("Status: proposed\nVerdict: go", "Verdict: go"), ("Status: proposed, and a long\n  tail", "  tail"), ("", "# T")):
    d0 = "# T\n\n" + (head + "\n\n" if head else "") + "## Decisions\n\nPriority: low\n"
    up, rep = merge(d0, "high")
    ls = up.split("\n")
    assert ls[ls.index("Priority: high") - (1 if head else 2)] == last and rep["priority"] == "high" and "priority: high" in m.summarize(rep), up
    assert merge(up, "force")[0] == up.replace(": high", ": force") and merge(up, "high")[1]["priority"] is None
    assert merge(up, "normal")[0] == d0, up
assert merge("# T\nPriority: high\nPriority: low\n\nx\n", "force")[0] == "# T\nPriority: force\n\nx\n"
assert merge("# T\ntext\n", "high")[0] == "# T\n\nPriority: high\n\ntext\n"
for d0 in ("---\nx: 1\n---\n\ntext\n", "text\n"):   # no title: under the front matter, else on top
    up = merge(d0, "high")[0]
    assert up == d0.replace("text", "Priority: high\n\ntext") and merge(up, "normal")[0] == d0, up
matter = "---\n# c\npriority: high\n---\n\n# T\n\nx\n"   # its key and its comment are neither the line nor the title
assert merge(matter, "low")[0] == matter.replace("# T", "# T\n\nPriority: low") and merge(matter, "normal")[0] == matter
rules = "---\n# T\nStatus: proposed\nPriority: high\n---\n\n## A\n"   # a header between two rules is no front matter
assert merge(rules, "low")[0] == rules.replace("high", "low")
ruled = "---\n# T\n**Status:** x\n## Plan\na\n---\nPriority: low\n"   # a rule in the body closes no front matter
assert m.doc_priority(ruled.split("\n")) == "normal" and merge(ruled, "high")[0] == ruled.replace("## Plan", "\nPriority: high\n## Plan")
yaml = "---\n## c\npriority: low\n---\n\n# T\n"   # a comment in the block, a fence with a space after it, a byte-order mark
for d0 in (yaml, yaml.replace("## c\n", "").replace("---\n", "--- \n"), "\ufeff" + yaml.replace("## c\n", "")):
    assert merge(d0, "high")[0] == d0 + "\nPriority: high\n" and merge(d0, "normal")[0] == d0, merge(d0, "high")[0]
listed = "# T\n\n- **Status:** x\n- **Owner:** y\n\n## A\n"
assert merge(listed, "low")[0] == listed.replace("y\n", "y\n\nPriority: low\n") and merge(merge(listed, "low")[0], "normal")[0] == listed
for under in ("- Owner: y", "> kept", "| a | b |"):
    assert merge("# T\n\nStatus: x\n%s\n\n## A\n" % under, "low")[0] == "# T\n\nStatus: x\n%s\n\nPriority: low\n\n## A\n" % under
tight = doc.replace("proposed\n\n## Decisions\n\n", "proposed\n")   # a D-list straight under the Status line is no part of its paragraph
assert merge(tight, "high")[0] == tight.replace("proposed\n", "proposed\nPriority: high\n")

inner = "# T\n\n" + item.replace("Answer:\n", "Answer: A\n\n  Status: fine as it is\n") % (1, 1) + item % (2, 2)   # a Status line inside an item is not the doc's
up = merge(inner, "high")[0]
assert up.startswith("# T\n\nPriority: high\n\n- **D1") and m.merge(up, {"items": {"D1": "B"}})[1]["changed"] == ["D1"], up

# a Save's priority by time, on dated commits: each Repo is the doc's branch, pull() a take-in at that second
m.owner_viewer = lambda name: name != "guest"
T0 = 1767225600
iso = lambda t: dt.datetime.fromtimestamp(T0 + t, dt.timezone.utc).isoformat()
class Repo:
    def __init__(s):
        s.d, s.text, s.seen = tempfile.mkdtemp(dir=sys.argv[2]), doc, {}
        s.git("init", "-q", "-b", "claude/t"); s.git("commit", "-q", "--allow-empty", "-m", "main", t=-9)
        s.main = s.git("rev-parse", "HEAD"); s.commit(0)
    def git(s, *a, t=0):
        when = "%d +0000" % (T0 + t)
        env = dict(os.environ, **{"GIT_%s_%s" % (w, k): v for w in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "o"), ("EMAIL", "o@x"), ("DATE", when))})
        return subprocess.run(["git", "-C", s.d, *a], env=env, capture_output=True, text=True, check=True).stdout.strip()
    def commit(s, t):
        open(s.d + "/t.md", "w").write(s.text); s.git("add", "-A"); s.git("commit", "-q", "--allow-empty", "-m", "x", t=t)
    def shown(s, sv):   # the Save as its page sent it: naming the tip when the Save was first met
        return dict(sv, data=dict(sv["data"], sha=s.seen.setdefault(sv["seq"], s.git("rev-parse", "HEAD"))))
    def pull(s, t, *saves):
        out, s.rep, _, s.refused = m.fold_page_saves(s.d, "t.md", s.text, [s.shown(x) for x in saves])
        if out != s.text:
            s.text = out; s.commit(t)
        return s.word()
    def word(s): return m.doc_priority(s.text.split("\n"))
    def edit(s, t, word): s.text = "\n".join(m.set_priority(s.text.split("\n"), word)); s.commit(t)
    def curate(s, t, base=None): s.git("reset", "-q", "--soft", base or s.main); s.git("commit", "-q", "-m", "curated", t=t)
def sv(t, word=None, frm="", note=None, row="", quote="# T", **items):
    d = {"items": items, "savedAt": iso(t), **({"priority": word} if word else {}), **({"comments": [{"text": note, "quote": quote, "row": row}]} if note else {})}
    return {"seq": t, "at": iso(t), "from": frm, "data": d, "space": "sp-1"}   # as drain_saves keeps one
def after(want, *steps):
    """A fresh repo through STEPS, each (Repo method, args…): the doc's word at the end is WANT."""
    r = Repo()
    for verb, *args in steps:
        getattr(r, verb)(*args)
    assert r.word() == want, (r.word(), want, steps)
    return r
high, low = sv(10, "high", D1="A"), sv(30, "low", D2="B")
r = after("high", ("pull", 20, high))
assert m.receipt_what(r.rep) == "D1, priority high" and "Status: proposed\nPriority: high\n" in r.text
after("high", ("pull", 20, high), ("pull", 30, high))
after("low", ("pull", 20, high), ("edit", 40, "low"), ("pull", 50, high))            # 10530: a later edit, the Save read again
after("normal", ("pull", 20, high), ("edit", 40, "normal"), ("pull", 50, high))      # 11536: the line taken out on GitHub
back = sv(30, "normal", D2="B")
after("normal", ("pull", 20, high), ("pull", 40, back), ("pull", 50, high, back))    # 11536: …by a second Save, both read again from a fresh pin
after("low", ("pull", 40, high, low))                                                # one batch: the newest word
after("low", ("pull", 20, high), ("pull", 40, low))                                  # …and a later one from the same page load
after("high", ("edit", 5, "low"), ("pull", 20, high))                                # the owner's Save after an edit it had not seen
after("low", ("shown", high), ("edit", 15, "low"), ("pull", 20, high))           # an edit newer than a Save not yet read
after("normal", ("pull", 20, sv(10, "force", "guest", D1="A")))
after("high", ("pull", 20, high, sv(15, "force", "guest", D2="B")))                  # a guest's later word replaces nothing
after("high", ("pull", 20, sv(10, "high")))                                          # a word alone in its Save
after("normal", ("pull", 20, sv(10, "urgent", D1="A")))
r = after("high", ("pull", 40, high, sv(30, "low", D2="- **D1 — x**")))              # a refused Save's word goes with it
assert len(r.refused) == 1
row = dict(note="why?", row="A", quote="| B | y1 |")                                 # 16760: a row's note pushed 45 lines down, read again
far = sv(35, note="\n".join("line %d" % i for i in range(45)), row="B", quote="| B | y1 |")
after("low", ("pull", 20, sv(10, "high", **row)), ("edit", 30, "low"), ("pull", 36, far), ("pull", 50, sv(10, "high", **row)))
after("high", ("pull", 20, sv(10, note="why?", row="A", quote="| B | y2 |")), ("pull", 40, sv(30, "high", **row)))   # …and its words on another table first
for c in "\u2028\x0b\x0c\x85\r":                                                     # 11675: a character only some splits take for a line's end
    odd = sv(10, "high", note="one%stwo" % c)
    r = after("low", ("pull", 20, odd), ("edit", 30, "low"), ("pull", 50, odd))
    assert r.text.count("two") == 3, r.text   # each D-item's `B — two`, and one copy of the note
r = Repo(); r.text += "\n## Plan\n\nPriority: force\n"; r.commit(15)
assert r.pull(20, high) == "high"   # a line in the doc's body, newer than the Save, is no change of the word
after("normal", ("pull", 20, high), ("edit", 40, "normal"), ("curate", 60), ("pull", 70, high))     # curated to one commit: no trace of either change
after("low", ("edit", 5, "low"), ("pull", 20, high), ("edit", 40, "low"), ("curate", 60), ("pull", 70, high))
r = after("high", ("commit", 18), ("pull", 20, high))                                # a take-in within the Save's own second is newer too
near = lambda at: m.saves_priority([dict(r.shown(high), at="%s.%s+00:00" % (iso(20)[:19], at), data=dict(r.shown(high)["data"], priority="low"))], r.d, "HEAD", "t.md")
runs, real = [], m._run_git_raw; m._run_git_raw = lambda top, args, **k: runs.append(args) or real(top, args, **k)
tip = r.git("rev-parse", "HEAD"); m.priority_moved(r.d, "HEAD", "t.md", tip); m._run_git_raw = real   # from the page's commit on: a partial clone fetches no older version
assert any("log" in a and "%s..HEAD" % tip in a for a in runs) and not any("show" in a for a in runs), runs
assert near("900") is None and m.saves_priority([dict(r.shown(high), at=iso(21))], r.d, "HEAD", "t.md") == "high"
# landed on main, edited there and merged back: the merge hides neither change
r = Repo(); base = r.git("rev-parse", "HEAD"); r.pull(20, high); r.edit(40, "normal"); end = r.text + "\nStamped.\n"
r.git("checkout", "-q", "-b", "main2", base); r.text = end; r.commit(50); r.git("checkout", "-q", "claude/t"); r.git("merge", "-q", "-m", "Merge main", "main2", t=60)
assert r.git("show", "HEAD:t.md") == end.strip() and r.pull(70, high) == "normal"
# a merge that settles the word itself is its change: a Save from before it, taken in already, sets nothing
r = Repo(); r.edit(5, "force"); base = r.git("rev-parse", "HEAD"); r.edit(20, "high"); late = r.shown(sv(50, "high", D1="A"))
r.git("checkout", "-q", "-b", "main2", base); r.edit(40, "low"); r.git("checkout", "-q", "claude/t")
r.git("merge", "-q", "-X", "theirs", "-m", "Merge main", "main2", t=60)
assert r.word() == "low" and m.priority_moved(r.d, "HEAD", "t.md", late["data"]["sha"]) == T0 + 60 and r.pull(70, late) == "low"
for how in ("off", "first-parent", "remerge"):   # …whatever the login has git log show of a merge
    r.git("config", "log.diffMerges", how); assert m.priority_moved(r.d, "HEAD", "t.md", late["data"]["sha"]) == T0 + 60, how
# …one that only brings the page's own side, word and all, to a checkout without it is none: a Save from between still counts
r = Repo(); r.git("checkout", "-q", "-b", "origin2"); r.edit(20, "high"); mid = r.shown(sv(28, "low", D1="A")); end = r.text
r.git("checkout", "-q", "claude/t"); r.git("commit", "-q", "--allow-empty", "-m", "local", t=25); r.git("merge", "-q", "-m", "Merge", "origin2", t=30)
assert r.git("show", "HEAD:t.md") == end.strip() and r.pull(40, mid) == "low" and r.pull(50, mid) == "low"
r.edit(60, "force"); assert r.pull(70, mid) == "force"   # read again after a later edit, it sets nothing
# the branch's own word, set before the Save, stands through a merge of a main that holds the page's commit too
r = Repo(); mid = r.shown(sv(50, "low", D1="A")); r.git("branch", "main2"); r.edit(20, "high"); r.git("checkout", "-q", "main2")
r.git("commit", "-q", "--allow-empty", "-m", "main", t=40); r.git("checkout", "-q", "claude/t"); r.git("merge", "-q", "-m", "Merge main", "main2", t=60)
assert r.pull(70, mid) == "low"
# docs git takes for binary have a history too
r = Repo(); open(r.d + "/.gitattributes", "w").write("*.md -diff\n"); r.pull(20, high); r.edit(40, "low"); assert r.pull(50, high) == "low"
# …and so do docs with a text-conversion driver that drops the line
r = Repo(); open(r.d + "/.gitattributes", "w").write("*.md diff=x\n"); r.git("config", "diff.x.textconv", "sed /^Priority:/d")
r.pull(20, high); r.edit(40, "low"); assert r.pull(50, high) == "low"
# a note's own `Priority:` line is the owner's words: never the header's line, nor changed or taken out by the Save's word
for word, want in (("low", "low"), ("normal", "normal"), (None, "normal")):
    said = sv(10, word, note="run it today\nPriority: force", quote="Status: proposed")
    r = after(want, ("pull", 20, said), ("pull", 30, said))
    assert "run it today\n│ Priority: force\n" in r.text and r.text.count("force") == 1, r.text
# …nor is one in an answer at the margin or in feedback, in a doc with no `## ` above them, taken in with the word or before it
flat = "# T\n\nStatus: proposed\n\n**D1. Which?**\n\n- A — one\n- B — two\n\n➤ Recommended: A\n\n➤ Answer:\n"
fb = sv(10, "low"); fb["data"]["feedback"] = "hello\nPriority: force"
for text, said in ((flat, sv(10, "low", D1="B\n\nPriority: force")), ("# T\n\nStatus: proposed\n\n**Open feedback.**\n", fb)):
    r = Repo(); r.text = text; r.commit(5)
    assert r.pull(20, said) == "low" and "Priority: force" in r.text and r.pull(40, sv(30, "normal")) == "normal" and "Priority: force" in r.text, r.text
# a `status:` line in a note is no Status line: the word goes under the doc's own, and the note stays whole
r = Repo(); r.text = "# T\nWritten by x.\nStatus: proposed\nVerdict: go\n\n## A\n"; r.commit(5)
assert r.pull(20, sv(10, "high", note="the word is wrong\nstatus: fine as it was\n\nand fix the date")) == "high"
assert "status: fine as it was\n│\n│ and fix the date\n" in r.text and "Verdict: go\nPriority: high\n" in r.text, r.text
# a line above the doc's Status, in a note or not, that reads like a heading, a D-item or feedback: the word is set once and read back
top = "# T\nWritten by x.\nStatus: proposed\nVerdict: go\n\n## A\n"
for said in ("look at\n## why\nbecause", "look at\nD9 — drop it", "look at\nOpen feedback: x"):
    r = Repo(); r.text = top; r.commit(5); first = sv(10, "high", note=said)
    assert [r.pull(t, first) for t in (20, 21, 22)] == ["high"] * 3 and r.text.count("Priority:") == 1, r.text
    assert r.pull(40, sv(30, "low")) == "low" and r.pull(60, sv(50, "normal")) == "normal" and "Priority:" not in r.text, r.text
# …and an owner's own line under that Status is read, and changed in place, below a note too
for d0 in ("# T\n\nStatus: x\n\n**%s, 2026-12-24:** look at\nD9 — drop it\n\nVerdict: go\nPriority: high\n" % m.OWNER,
           "# T\n\n**%s, 2026-12-24:** look at\nD9 — drop it\n\nStatus: x\nPriority: high\n" % m.OWNER, "# Open feedback on the board\n\nStatus: x\nPriority: high\n",
           "# T\n- D1 — answered A\n\nStatus: x\nPriority: high\n", "# T\nOpen feedback: none so far\n\nStatus: x\nPriority: high\n"):
    assert m.doc_priority(d0.split("\n")) == "high" and merge(d0, "low")[0] == d0.replace("high", "low"), d0
# the new line never splits a note: one whose line reads as a title, one straight under the Status line
for d0 in ("text\n\n**%s, 2026-12-24:** see\n# big\nbecause\n", "# T\n\nStatus: x\n**%s, 2026-12-24:** look at\nD9 — drop it\n\n## A\n"):
    up = merge(d0 % m.OWNER, "high")[0]
    assert m.doc_priority(up.split("\n")) == "high" and (d0 % m.OWNER).split("**", 1)[1].split("\n\n")[0].strip() in up and up.count("Priority:") == 1, up
# a feedback lead straight under the Status lines is no part of their paragraph
for lead in ("**Open feedback.**\n", "Verdict: go\nOpen feedback:\n"):
    r = Repo(); r.text = "# T\n\nStatus: proposed\n" + lead; r.commit(5)
    assert [r.pull(t, sv(10, "high")) for t in (20, 21)] == ["high"] * 2 and r.text.count("Priority:") == 1, r.text
# a doc with CRLF line ends: a `priority:` key in its front matter is no header line in its history either
r = Repo(); r.git("config", "core.autocrlf", "false"); r.text = "---\r\npriority: high\r\n---\r\n" + doc.replace("\n", "\r\n"); r.commit(5)
old = r.shown(sv(30, "force", D1="A")); r.text = r.text.replace("proposed\r\n", "proposed\r\nPriority: low\r\n"); r.commit(40)
assert m.priority_moved(r.d, "HEAD", "t.md", old["data"]["sha"]) == T0 + 40 and m.saves_priority([old], r.d, "HEAD", "t.md") is None
assert [m.priority_at(r.d, c, "t.md") for c in ("HEAD^", "HEAD")] == ["normal", "low"]
assert [m.owner_priority(r.d, c, "t.md") for c in ("HEAD^", "HEAD")] == [None, "low"]   # nor to the queue's read
# an old version that is no UTF-8 is read like any other
r = Repo(); r.edit(5, "low"); open(r.d + "/t.md", "ab").write(b"caf\xe9\n"); r.git("commit", "-qam", "x", t=6); r.commit(7)
r.git("checkout", "-q", "HEAD^", "--", "t.md"); r.git("commit", "-qm", "x", t=8); raw = open(r.d + "/t.md", "rb").read().replace(b"Priority: low", b"Priority: force")
open(r.d + "/t.md", "wb").write(raw); r.git("commit", "-qam", "x", t=9); r.edit(10, "low")
assert r.pull(20, sv(15, "high", D1="A")) == "high"
# the doc renamed since, a page commit that is no commit, and another branch's history: no word; a git that fails: a Stop, never "none"
r = Repo(); r.pull(20, high); r.git("mv", "t.md", "u.md"); r.git("commit", "-qm", "mv", t=45)
word = lambda ref="HEAD", rel="u.md", **d: m.saves_priority([dict(high, at=iso(90), data=dict(high["data"], **d))], r.d, ref, rel)
assert [word(**r.shown(high)["data"]), word(sha="--output=x"), word(sha="0" * 40), word(sha=None), word(sha=r.main)] == [None] * 5
assert word(sha=r.git("rev-parse", "HEAD")) == "high" and word(sha=r.git("rev-parse", "HEAD"), ref=r.main) is None
real, m._run_git_raw = m._run_git_raw, lambda top, args, **k: subprocess.CompletedProcess(args, 128, "", "damaged") if args[0] == "rev-list" else real(top, args, **k)
try:
    word(sha=r.git("rev-parse", "HEAD")); raise SystemExit("a git that failed read as an answer")
except m.Stop:
    r = Repo(); assert r.pull(20, high) == "normal" and r.rep["changed"] == ["D1"]   # the lookout's fold keeps the answer
m._run_git_raw = real
print("PASS")
PY2
mkdir "$T/prio"
check "$(python3 "$T/priority.py" "$B/keel" "$T/prio" 2>&1)" "PASS" "course-priority-steps-s3-redo S1: a Save sets the header's Priority line by time: the newest owner's word, never a Save read again, one older than an edit, a guest's, a refused one or one whose page commit is gone; normal takes the line out"
cat > "$T/prio_switch.py" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader as L
from unittest.mock import patch
m = L("k", sys.argv[1]).load_module()
doc = "# T\n\nStatus: proposed\n\n## Decisions\n\n- **D1 — Which?**\n  - A — one\n  - B — two\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n"
hi = doc.replace("Status: proposed", "Status: proposed\nPriority: high")
page = lambda text, rel="docs/t.md", branch="claude/t", team=None: m.render_form(
    text, "t.md", sheep={"rel": rel, "sha": "a" * 40, "branch": branch, "team": team})[0]
off = lambda h: 'data-prio="high" disabled' in h
h = page(hi)
assert '"priority": "high"' in h and "it goes with your next answer" in h and not off(h)
assert '"priority": "normal"' in page(doc)
done = doc.replace("Answer:", "Answer: A")
empty = "# T\n\nStatus: proposed\n\n## Plan\n\nText.\n"
for h, why in ((m.render_form(doc, "t.md")[0], "not on spacesheep"),
               (m.render_form(doc, "t.md", post="/answers")[0], "not on spacesheep"),
               (page(doc, branch="main"), "has landed"), (page(doc, branch="feature/x"), "no claude/* one"),
               (page(done), "no decision is open here"), (page(empty), "no decision is open here"),
               (page(doc, "docs/handoff/t.md"), "a brief's own"), (page(doc, m.COURSE_REL), "no build starts"),
               (page(doc, team="t-crew"), "keel/owner-viewers is unset")):
    assert off(h) and why in h, why
with patch.object(m, "_config_lines", lambda k: ["sam"] if k == m.OWNER_VIEWERS_KEY else None):
    assert not off(page(doc, team="t-crew"))
open(sys.argv[2], "w").write(m.JS)
print("PASS")
PY2
check "$(python3 "$T/prio_switch.py" "$B/keel" "$T/page.js" 2>&1)" "PASS" "course-priority-steps-s3-redo S4: data.priority carries the doc's word; the switch is enabled on a claude/* spacesheep page with an open item (and a Team page with keel/owner-viewers set) and disabled with why elsewhere"
has "$T/page.html" '<div class="cmode cprio" id="prio"><span class="cl">Priority</span>' "the priority switch…"
has "$T/page.html" '<div class="cmode" id="modes"><span class="cl">Skipper mode</span>' "…beside the mode switch"
has "$T/page.html" '<div class="takeall" id="takeall" hidden></div>' "Accept all's second question, waiting"
check "$(python3 -c 'import sys; h=open(sys.argv[1]).read(); print(h.index("window.KDC = {}") < h.index("var KDC = window.KDC || {"))' "$T/page.html")" "True" "the component's script before the page's"
"$B/keel" ui list > "$T/list.out"; has "$T/list.out" "decision.js" "keel ui list names the component's files"
AP="$(printf "ar%sa-" i)"   # the accessibility prefix, never written out: the gate's word list holds it
lacks "$U/decision.js" "$AP" "no attribute by the accessibility prefix in the component (the publish gate's trap)"
lacks "$U/decision.css" "$AP" "…nor in its CSS"
cp -R "$U" "$T/ui"; rm "$T/ui/decision.js"
KEEL_UI_DIR="$T/ui" "$B/keel" build "$T/doc.md" -o "$T/bare.html" > /dev/null 2> "$T/bare.err"; check "$?" "0" "a missing component file: the page still builds"
has "$T/bare.err" "without the decision component" "…and says what it went without"
has "$T/bare.html" 'id="save"' "…its Save still there"
has "$T/bare.html" '<textarea id="ans-D1" rows="2" placeholder="A letter, words, or both" title="Your answer to D1">' "…and the answer box itself the field, not hidden"
lacks "$T/bare.html" 'id="free-D1"' "…with no words row nothing would read"
lacks "$T/bare.html" 'id="take-D1"' "…and no Take, nor Accept all, whose guard is the component's"
lacks "$T/bare.html" 'data-act="takecond"' "…nor the conditional's Take"
has "$T/bare.html" 'conditional, so no mode takes it</em></span>' "…and its conditional line says nothing of a take, which only the component's CSS would hide"
lacks "$T/bare.html" 'id="acceptall"' "…(Accept all)"
lacks "$T/bare.html" 'id="prio"' "…nor the priority switch"

# A doc with no checkout is tiered by its decision lines.
cp "$T/doc.md" "$O/d.md"; "$B/keel" build "$O/d.md" -o "$O/d.html" > /dev/null
check "$(grep -oE 'id="card-D[12]"[^>]*data-tier="[a-z]+"' "$O/d.html" | sed -E 's/.*card-(D[0-9]).*tier="([a-z]+)"/\1:\2/' | tr '\n' ' ')" \
  "D1:safe D2:irreversible " "a doc in no checkout uses its own reversible marks"
check "$(python3 - "$B/keel" "$T/doc.md" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader as L
from unittest.mock import patch
m = L("compat", sys.argv[1]).load_module()
text = m.Path(sys.argv[2]).read_text()
lines, items, _ = m.parse(text)
with patch.object(m.Path, "read_text", side_effect=AssertionError("contract read")), \
     patch.object(m, "git", side_effect=AssertionError("checkout read")):
    old = m.doc_physical(m.Path("/absent/docs/d.md"))
    print(old == "- physical: none", m.dnd_held(items[0], lines, old) is None,
          m.dnd_held(items[0], lines, object()) is None)
print(all(f("/absent") == "- physical: none" for f in (m.checkout_physical, m.contract_physical, m.page_physical)),
      m.decision_tier(items[0], lines, False) == m.decision_tier(items[0], lines),
      m.build(text, "d.md", draw=False, physical=False) == m.build(text, "d.md", draw=False))
PY2
)" "True True True
True True True" "older Wharf's and helm's helpers and physical arguments stay inert, without reading a checkout or contract"
lacks "$T/page.html" 'id="take-D4"' "no card-footer Take on a conditional (its Take is 'as written', on its Recommended line)"
lacks "$T/page.html" 'id="take-D5"' "…nor on an unmarked one"
has "$T/page.html" 'id="take-D1"' "…while a plain pick has it"
has "$T/page.html" 'title="yours — dnd holds it; plain yolo takes it (unmarked)"' "an unmarked pick's tier says plain yolo takes it"
check "$(python3 - "$B/keel" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
opts = [["A", "one"], ["B", "two"]]
print(" ".join(m.pick_letter({"recommended": r, "options": opts}) or "-" for r in ("B", "B, cheaper", "B.", "**B**", "B — why", "A simple start", "A if X, else B")))
PY2
)" "B B B B B - -" "the recommended letter as yolo reads it: B, B with a comma or a stop, bold B, B — why; never the article A, never a condition"

# the older pre-filled shape keeps its options as anchored lines; a fold reads the pick as plain text
cat > "$T/old.md" <<'EOF'
# Older shapes

- **D1 — Keep both caches**
  - A — keep `--fast` on, per [the note](https://example.com/x) and **always**
  - B — drop one

  ➤ Answer: A — every host, as recommended

- **D2 — Where it runs**
  - A — keep `--fast` on, per [the note](https://example.com/x) and **always**
  - B — elsewhere

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

- **D3 — Cap park: the build stopped at its cap** (no Recommended line, by design).
  - A — one more fix round
  - B — split and redo
  - C — stop here

  | | Gets | Costs or risks | Outcome when |
  | --- | --- | --- | --- |
  | A | the findings fixed | one more run | when its loop ends |
  | B | a step that fits | a design pass | at the redesign |
  | C | nothing spent | findings stay open | never |

  Reversible: no

  ➤ Answer:

- **D4 — Old: an architect's pre-filled letter** (before 2026-10-04's shape).
  - A — one
  - B — two

  ➤ Answer: B

- **D5 — Cap park: the owner's letter from the page** (no Recommended line, by design).
  - A — one more fix round
  - B — split and redo

  ➤ Answer: B
EOF
"$B/keel" build "$T/old.md" -o "$T/old.html" > /dev/null
check "$(python3 -c 'import re,sys; h=open(sys.argv[1]).read(); c=re.search(r"<section class=\"dq[^\"]*\" id=\"card-D1\".*?</section>", h, re.S).group(0); print(len(re.findall(r"<div class=\"opt\" data-at=", c)), c.count("data-letter="))' "$T/old.html")" "2 0"   "a pre-filled decision's options stay anchored lines a note can take, never picks that would replace its answer"
has "$T/old.html" '<span class="what">keep --fast on, per the note and always</span>' "a folded decision's pick reads as plain text, its Markdown off"
# an older-shape item with nothing pre-filled (build-review's Cap park and Redesign? items) draws its options as picks
# (cap-answer-on-page, 2026-11-24): its tier stays yours, so no mode takes it, and its table folds into the buttons
check "$(python3 -c 'import re,sys; h=open(sys.argv[1]).read(); c=re.search(r"<section class=\"dq[^\"]*\" id=\"card-D3\".*?</section>", h, re.S).group(0); print(" ".join(re.findall(r"data-letter=\"([A-Z])\"", c)), re.search(r"data-tier=\"(\w+)\"", c).group(1), re.search(r"data-cls=\"([\w ]+)\"", c).group(1), c.count("class=\"tro\""), "chip-D3\">open" in c)' "$T/old.html")" \
  "A B C yours no pick 3 True" "an empty old-shape box with options: buttons A B C, tier yours, its trade-offs folded in, the chip open"
# round 4's verifier: a lone letter is a pick only on build-review's own items; an older doc's pre-filled letter keeps
# main's card, its options anchored lines and no buttons
check "$(python3 -c 'import re,sys; h=open(sys.argv[1]).read(); c=lambda i: re.search(r"<section class=\"dq[^\"]*\" id=\"card-%s\".*?</section>" % i, h, re.S).group(0); print(c("D4").count("data-letter="), " ".join(re.findall(r"data-letter=\"([A-Z])\"", c("D5"))))' "$T/old.html")" \
  "0 A B" "a pre-filled lone letter on an older item: no buttons; on a Cap park item: its buttons"
cat > "$T/two.md" <<'EOF'
# Two runs

- **D1 — Which road**
  - A — the first
  - B — the second

  Reversible: yes

  ➤ Recommended: A

  If A, then which:
  - A — this one
  - B — that one

  ➤ Answer:
EOF
"$B/keel" build "$T/two.md" -o "$T/two.html" > /dev/null
check "$(python3 -c 'import sys; h=open(sys.argv[1]).read(); print(h.count("id=\"free-D1\""), h.index("id=\"free-D1\"") > h.rindex("title=\"Options for D1\""))' "$T/two.html")" "1 True" \
  "options in two runs: one words row, in the last group (the owner's words last)"
# …and a trade-offs table under the first run folds into the first run's buttons only (the third landing review)
awk '{print} /^  - B — the second$/ {print ""; print "  | | Gets | Costs or risks | Outcome when |"; print "  | --- | --- | --- | --- |"; print "  | A | one road | slower | at the landing |"; print "  | B | two roads | dearer | after S1 |"}' "$T/two.md" > "$T/two-trade.md"
"$B/keel" build "$T/two-trade.md" -o "$T/two-trade.html" > /dev/null
check "$(grep -o 'class="tro"' "$T/two-trade.html" | wc -l | tr -d ' ') $(grep -o 'class="opt[a-z ]*traded"' "$T/two-trade.html" | wc -l | tr -d ' ') $(grep -c 'one road' "$T/two-trade.html")" "2 2 1" \
  "options in two runs: the trade-offs rows fold into the first run's buttons only, never the sub-question's"

echo "the trade-offs table (d-tradeoffs, 2026-11-08)"
cat > "$T/trade.md" <<'EOF'
# Trade-offs

## Decisions

- **D1 — Gate or key** (the builder host shows no sessions).
  - A — gate now
  - B — key at once
  - C — leave it

  | | Gets | Costs or risks | Outcome when |
  | --- | --- | --- | --- |
  | A | a gate that fails closed | nothing shows until the probe | after S1's probe |
  | **B** | sessions visible | a key before its probe | at the landing |
  | C — leave it | nothing to build | no sessions | never |

  Reversible: yes

  ➤ Recommended: B

  ➤ Answer:

- **D2 — No table**
  - A — the first
  - B — the second
  - C — the third

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

- **D3 — A table that names no option**
  - A — the first
  - B — the second

  | | Gets | Outcome when |
  | --- | --- | --- |
  | A | one | now |
  | Z | two | later |

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:
EOF
"$B/keel" build "$T/trade.md" -o "$T/trade.html" > /dev/null
card() { python3 -c 'import re,sys; print(re.search(r"<section class=\"dq[^\"]*\" id=\"card-%s\".*?</section>" % sys.argv[2], open(sys.argv[1]).read(), re.S).group(0))' "$T/trade.html" "$1"; }
card D1 > "$T/trade-D1"; card D2 > "$T/trade-D2"; card D3 > "$T/trade-D3"
check "$(grep -o 'class="opt[a-z ]*traded"' "$T/trade-D1" | wc -l | tr -d ' ') $(grep -c '<table' "$T/trade-D1")" "3 0" "each row drawn in its option's button, the table not again under them"
has "$T/trade-D1" '<span class="tro" data-at="13" data-q="| C — leave it | nothing to build | no sessions | never |" data-row="B"><span class="trc"><span class="trl">Gets</span><span class="trv">sessions visible</span></span><span class="trc"><span class="trl">Costs or risks</span><span class="trv">a key before its probe</span></span><span class="trc when"><span class="trl">Outcome when</span><span class="trv">at the landing</span></span></span></button>' \
  "…B's row beside B (a bold letter read as B), its outcome cell marked"
lacks "$T/trade-D1" 'opts grid' "…and three short options with trade-offs stack as rows, never side by side"
check "$(grep -c 'traded\|class="tro"' "$T/trade-D2") $(grep -c 'opts grid' "$T/trade-D2")" "0 1" "an item without a table renders as before: no trade-offs, its short options side by side"
check "$(grep -c 'traded' "$T/trade-D3") $(grep -c '<table' "$T/trade-D3")" "0 1" "a table with a row that names no option stays a table, under the options"
# each folded row keeps the anchor its table row had (the first landing review): a note under the table, by the row's
# first cell, and the same spacesheep ids, so a comment on a row survives the fold
check "$(python3 - "$B/keel" "$T/trade.md" <<'PY'
import sys
from importlib.machinery import SourceFileLoader as L
m = L("trade_anchor", sys.argv[1]).load_module()
_, _, _, _, ctx = m.page_parts(open(sys.argv[2]).read(), page=True, draw=False)
print(13 in ctx["anchors"], sorted(v["row"] for v in ctx["ss"].values() if v["at"] == 13))
PY
)" "True ['A', 'B', 'C — leave it']" "…each row still anchored as a table row: a note under the table, its spacesheep id kept"
# the second landing review: an empty row is still drawn with its id, ids are taken in page order, a per-option cost
# table above the trade-offs table never stands for it, and a tap on a folded row notes it only on the option already picked
sed -e 's/^  | B | sessions visible | a key before its probe | at the landing |$/  | B | | | |/' "$T/trade.md" > "$T/trade-empty.md"
awk '{print} /^  - C — leave it$/ {print ""; print "  | | Cost (list) | Effective |"; print "  | --- | --- | --- |"; print "  | A | $1 | $1 |"; print "  | B | $2 | $2 |"}' "$T/trade.md" > "$T/trade-cost.md"
check "$(python3 - "$B/keel" "$T/trade-empty.md" "$T/trade.md" "$T/trade-cost.md" <<'PY'
import re, sys
from importlib.machinery import SourceFileLoader as L
m = L("trade_ids", sys.argv[1]).load_module()
out = []
for f in sys.argv[2:]:
    lines, items, _, parts, ctx = m.page_parts(open(f).read(), page=True, draw=False)
    html = "".join(p if isinstance(p, str) else "" for p in parts)
    on_page = re.findall(r'data-ss-id="([^"]+)"', html)
    out.append("%s %s" % (all(i in on_page for i in ctx["ss"]), [i for i in on_page if i in ctx["ss"]] == list(ctx["ss"])))
d1 = re.search(r'<section class="dq[^"]*" id="card-D1".*?</section>', html, re.S).group(0)
out.append("%d %d" % (d1.count("Outcome when"), d1.count("<table")))
print(" | ".join(out))
PY
)" "True True | True True | True True | 3 1" "an empty row keeps its id on the page, ids in page order, and the trade-offs table folds past a cost table above it"
has "$T/trade.html" 'var tro = t.closest(".opt .tro[data-at]"), ob = tro && tro.closest("button.opt");' "a tap on a folded row's cells notes it only on the option already picked; elsewhere it picks"
has "$T/trade.html" 'if (tro && main.contains(tro) && ob && ob.classList.contains("pick") && !ob.closest('\''.dq[data-pick="any"]'\'')) {' "…the gate reads the option's pick, with pick-any cells left to toggle"
has "$T/trade.html" 's.querySelectorAll("button.opt[data-letter]").forEach(function(x){ x.classList.toggle("pick", x === b); });' "…and a page without the component moves the pick with its box, so the gate reads the answer there too"
has "$T/trade.html" 'else if (el.closest("button.opt")) { var g = el.closest(".opts"); g.parentNode.insertBefore(box, g.nextSibling); }' "…and its note box goes under the options, never inside a button"
printf '{"items": {"D1": "B", "D3": "A"}, "feedback": ""}' > "$T/trade.json"
cp "$T/trade.md" "$T/trade-saved.md"
"$B/keel" merge "$T/trade-saved.md" "$T/trade.json" --write > /dev/null
grep '^  |' "$T/trade.md" > "$T/tables-before"
grep '^  |' "$T/trade-saved.md" > "$T/tables-after"
check "$(diff "$T/tables-before" "$T/tables-after" > /dev/null && echo same) $(grep -c '^  B$' "$T/trade-saved.md")" "same 1" \
  "a Save round trip leaves both tables byte-identical, the answer written under ➤ Answer:"

echo "option boundaries shared by parse, Course buttons and lint"
python3 - "$B/keel" <<'PY' || fails=$((fails+1))
import sys
from html.parser import HTMLParser
from importlib.machinery import SourceFileLoader
from unittest.mock import patch

m = SourceFileLoader("option_boundaries", sys.argv[1]).load_module()

class Buttons(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.letters = []
        self.picked = []
        self.feed(markup)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "button" and "data-letter" in attrs:
            self.letters.append(attrs["data-letter"])
            if "pick" in attrs.get("class", "").split():
                self.picked.append(attrs["data-letter"])

choices = "  - A — first\n  - B — second\n"
shapes = {
    "context bullets": "  - context one\n  - context two\n" + choices,
    "loose context bullets": "  - context one\n  - context two\n\n" + choices,
    "nested context": "  - context\n    - nested context\n" + choices,
    "deeper options": "  - context\n" + choices.replace("  -", "    -"),
    "paragraph": "  Some context.\n\n" + choices,
    "table": "  | Context | Value |\n  | --- | --- |\n  | cost | small |\n\n" + choices,
    "bold letters": choices.replace("A —", "**A** —").replace("B —", "**B** —"),
    "wrapped option": choices.replace("first\n", "first\n    wrapped text\n"),
    "top-level options": choices.replace("  -", "-"),
    "plain options": choices.replace("  - ", "  "),
    "fenced code": "  ```sh\n  echo example\n  ```\n\n" + choices,
    "fence after list": "  - context\n  ```sh\n  echo example\n  ```\n" + choices,
    "fenced fake choices": "  ~~~~md\n  - **D9 — Example.**\n" + choices + "  ~~~\n  ~~~~\n" + choices,
}
tail = "\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n"
for name, body in shapes.items():
    for marker in ("-", "1."):
        text = "# Choices\n\n%s **D1 — Pick one.** Context.\n%s%s" % (marker, body, tail)
        lines, items, _ = m.parse(text)
        assert len(items) == 1, (name, items)
        it = items[0]
        assert it["shape"] == "new", name
        parsed = [letter for letter, _ in it["options"]]
        rendered = Buttons(m.decision_html(it, {"lines": lines, "anchors": {}})).letters
        page = Buttons(m.build(text, "choices.md", draw=False)).letters
        assert parsed == rendered == page == ["A", "B"], (name, marker, parsed, rendered, page)
        assert not m.lint(text, strict=True)[0], (name, m.lint(text, strict=True)[0])
        merged, _ = m.merge(text, {"items": {"D1": "B"}, "notes": [], "feedback": ""})
        assert body in merged and m.parse(merged)[1][0]["answer"] == "B", name
    print("  ok   %s: parsed options = component buttons = Course buttons; lint and Save" % name)

# Fences in the space after Recommended also keep source examples out of the choices.
text = "- **D1 — Pick one.**\n  ➤ Recommended: A\n\n" + shapes["fenced fake choices"] + "\n  ➤ Answer:\n"
assert [l for l, _ in m.parse(text)[1][0]["options"]] == ["A", "B"]
assert not m.lint(text)[0]
# No Answer marker yet: the author still gets all of the choices on the page.
text = "- **D1 — Pick one.**\n  ➤ Recommended: A\n\n" + choices
assert Buttons(m.build(text, "choices.md", draw=False)).letters == ["A", "B"]
assert not m.lint(text)[0]

# Missing Answer markers must not move the item boundary past its replies. Keep the
# choices on either side of Recommended, and the explicit-Answer forms as controls.
for before_rec in (True, False):
    author = "- **D1 — Pick one.**\n" + (choices if before_rec else "")
    author += "\n  Reversible: yes\n\n  ➤ Recommended: A\n\n" + ("" if before_rec else choices)
    for has_answer in (False, True):
        for reply in ("Reopened", "Done"):
            text = author + ("\n  ➤ Answer:\n" if has_answer else "") + "\n  > **%s.** Reviewed.\n" % reply
            lines, items, _ = m.parse(text)
            it = items[0]
            case = (before_rec, has_answer, reply)
            assert it["end"] <= next(k for k, line in enumerate(lines) if "> **" in line), case
            assert m.replied(it, lines), case
            assert m.reopened(it, lines) == (reply == "Reopened"), case
            assert m.answered(it, lines) == (reply == "Done"), case
            assert m.decision_tier(it, lines)[0] == ("yours" if reply == "Reopened" else "safe"), case
            held = m.dnd_held(it, lines)
            assert (held is not None and held.startswith("reopened")) if reply == "Reopened" else held is None, case
            assert [letter for letter, _ in it["options"]] == ["A", "B"], case
            assert Buttons(m.build(text, "choices.md", draw=False)).letters == ["A", "B"], case
            merged, _ = m.merge(text, {"items": {"D1": "B"}, "notes": [], "feedback": ""})
            assert "  > **%s.** Reviewed." % reply in merged, case
print("  ok   missing and explicit Answer markers preserve Reopened holds and Done status with either option placement")

# Source inside an old-shape item stays in its body; trailing replies stay outside it.
source = "  ```md\n  > **Reopened.** Example only.\n  ```\n"
for reply in ("Done", "Reopened"):
    text = "- **D1 — Review the source.** Context.\n\n" + source + "\n  > **%s.** Reviewed.\n" % reply
    lines, items, _ = m.parse(text)
    it = items[0]
    assert it["shape"] == "old" and it["answer_line"] is None and it["rec_line"] is None
    assert source.strip() in it["body"]
    assert it["end"] <= len(lines) - 2
    assert m.replied(it, lines)
    assert m.answered(it, lines) == (reply == "Done")
    assert m.reopened(it, lines) == (reply == "Reopened")
print("  ok   old-shape items retain fenced source and trailing Done/Reopened replies")

# A quote followed by an explicit Answer is context, not a trailing reply boundary.
for before_rec in (True, False):
    text = "- **D1 — Pick one.**\n" + (choices if before_rec else "")
    text += "\n  Reversible: yes\n\n  ➤ Recommended: A\n\n" + ("" if before_rec else choices)
    text += "\n  > Quoted context.\n\n  ➤ Answer: B\n"
    lines, items, _ = m.parse(text)
    assert items[0]["answer"] == "B"
    assert Buttons(m.build(text, "choices.md", draw=False)).picked == ["B"]
    assert not m.lint(text, strict=True)[0]
    merged, _ = m.merge(text, {"items": {"D1": "B"}, "notes": [], "feedback": ""})
    assert merged == text and merged.count("➤ Answer:") == 1
print("  ok   quoted context before an explicit Answer preserves its selected choice and Save adds no marker")

for later in ("  ```md\n  ➤ Answer: B\n  ```\n",
              "- **D2 — Another item.**\n  ➤ Answer: B\n",
              "## Another section\n➤ Answer: B\n"):
    text = "- **D1 — Pick one.**\n" + choices + "\n  ➤ Recommended: A\n\n  > **Reopened.** Reviewed.\n\n" + later
    lines, items, _ = m.parse(text)
    assert items[0]["answer_line"] is None and m.reopened(items[0], lines)
print("  ok   Answer examples in fences and markers past item boundaries never swallow a reopen")

# A plain quote is context, never a reply: only a bold-led one (`> **Done.**`) ends an item.
text = "- **D1 — Pick one.**\n  > From the review: risky.\n" + choices + "\n  Reversible: yes\n\n  ➤ Recommended: A\n"
lines, items, _ = m.parse(text)
it = items[0]
assert it["shape"] == "new" and [l for l, _ in it["options"]] == ["A", "B"], it
assert not m.answered(it, lines) and m.decision_tier(it, lines)[0] == "safe"
text = "- **D1 — Should we ship?** Context:\n  > The reviewer said it was risky.\n  More context.\n"
lines, items, _ = m.parse(text)
assert not m.answered(items[0], lines)
merged, _ = m.merge(text, {"items": {"D1": "B"}, "notes": [], "feedback": ""})
assert merged.index("More context.") < merged.index("➤ Answer:"), merged
print("  ok   a plain quote inside an item is context: options kept, unanswered, Save below it")

# A fence the item's indent does not hold, with no Recommended or Answer after it, is the doc's own:
# the item ends above it and Save writes the answer there.
for text in ("- **D6 — No answer line yet.** Body only.\n\n```\n- **D9 — example.**\n➤ Answer: no.\n```\n\nA closing paragraph.\n\n## Next\n",
             "- **D1 — Pick one.**\n" + choices + "\n  ➤ Recommended: A\n\n```sh\nmake deploy\n```\n\nA closing paragraph.\n\n## Next\n"):
    merged, _ = m.merge(text, {"items": {"D6" if "D6" in text else "D1": "B"}, "notes": [], "feedback": ""})
    assert merged.index("➤ Answer:") < merged.index("```"), merged
    assert "make deploy" not in m.parse(text)[1][0]["body"]
print("  ok   a fence past the item's indent with no marker after it stays outside the item")

# Fenced source right under the title never becomes the light question's text.
for gap in ("", "\n"):
    text = "- **D1 — Which command?**\n" + gap + "  ```sh\n  make deploy --all\n  ```\n\n" + choices + "\n  Reversible: yes\n\n  ➤ Recommended: A\n"
    q = m.light_question(m.parse(text)[1][0])
    assert "make deploy" not in q and not q.rstrip(".").endswith(" sh"), q
print("  ok   the light question skips fenced source")

# A numbered list with a code block under each step stays one list, the code inside each item.
steps = "1. First:\n   ```sh\n   one\n   ```\n2. Second:\n   ```sh\n   two\n   ```\n3. Third.\n"
html_ = m.render_md(steps.split("\n"))
assert html_.count("<ol>") == 1 and html_.count("<li") == 3 and html_.count("<pre") == 2, html_
assert html_.index("<pre") < html_.index("</li>"), html_
print("  ok   a fence under a list item renders inside it and the numbering goes on")
for after in ("   Expected: ok.\n", "   - a note about it\n"):
    steps = "1. First:\n   ```sh\n   one\n   ```\n" + after + "2. Second.\n3. Third.\n"
    html_ = m.render_md(steps.split("\n"))
    assert html_.count("<ol>") == 1 and html_.count("<pre") == 1, (after, html_)
    assert "Second." in html_ and "<li" in html_[html_.index("Second.") - 40:html_.index("Second.")], html_
html_ = m.render_md("1. First:\n   ```sh\n   cat > f <<EOF\nline one\nEOF\n   ```\n".split("\n"))
assert "\nline one\nEOF</code>" in html_, html_
print("  ok   text or a sub-list after a fence in a list item stays in the item; code at column 0 keeps its text")

# A bold-led quote is context when the item goes on after it: a Recommended line or more prose.
text = "- **D1 — Pick a road.** Context.\n  > **Note.** the review said so.\n" + choices + "\n  ➤ Recommended: A\n"
lines, items, _ = m.parse(text)
assert items[0]["shape"] == "new" and [l for l, _ in items[0]["options"]] == ["A", "B"]
assert not m.answered(items[0], lines)
text = "- **D1 — Pick a road.**\n  > **Context.** the review said so.\n  More prose about the road.\n" + choices
lines, items, _ = m.parse(text)
assert [l for l, _ in items[0]["options"]] == ["A", "B"] and not m.answered(items[0], lines)
merged, _ = m.merge(text, {"items": {"D1": "B"}, "notes": [], "feedback": ""})
assert merged.index("> **Context.**") < merged.index("➤ Answer:"), merged
# The same with a blank line between the quote and the item's next paragraph (the narrow round's case).
text = "- **D1 — Should we ship?** The review said:\n\n  > **Risky.** The deploy touches prod.\n\n  Should we go ahead anyway?\n  - A — ship today\n  - B — wait a week\n\n## Next\n"
lines, items, _ = m.parse(text)
assert items[0]["end"] == 7 and [l for l, _ in items[0]["options"]] == ["A", "B"], items[0]
assert not m.answered(items[0], lines) and not m.lint(text)[0]
merged, _ = m.merge(text, {"items": {"D1": "B"}, "notes": [], "feedback": ""})
assert merged.index("go ahead anyway?") < merged.index("➤ Answer:") < merged.index("## Next"), merged
# A reply past a blank line stays a reply when what follows is the doc's column-0 prose or the next item.
for after in ("The doc goes on.\n", "- **D2 — Next one?**\n" + choices):
    text = "- **D1 — Pick a road.**\n" + choices + "\n  > **Done.** shipped it.\n\n" + after
    lines, items, _ = m.parse(text)
    assert m.answered(items[0], lines), (after, items[0])
print("  ok   a bold-led quote the item goes on after is context, not a reply")

# No Answer yet: prose below the Recommended line (and its options) is the doc's, not the item's.
for after, reply in (("Reversible: no — deleting the branch.\n", False), ("> fine, A it is\n", True)):
    text = "- **D1 — Pick one.**\n" + choices + "\n  ➤ Recommended: A\n\n" + after
    lines, items, _ = m.parse(text)
    it = items[0]
    assert it["reversible"] is None and m.replied(it, lines) == reply, (after, it)
text = "- **D1 — Pick one.**\n  ➤ Recommended: A\n\n" + choices + "\nThe section goes on.\n"
it = m.parse(text)[1][0]
assert [l for l, _ in it["options"]] == ["A", "B"] and "section goes on" not in "\n".join(m.between(it, text.split("\n")))
print("  ok   an item with no Answer ends at its Recommended line or the option run under it")

# An unbulleted option-shaped line may be prose: lint warns; a bulleted one fails.
text = "- **D1 — Pick one.**\n  I — personally — think this matters.\n" + choices + tail
errors, warnings = m.lint(text)
assert not any("not read as an option" in e for e in errors) and any("not read as an option" in w for w in warnings), (errors, warnings)
print("  ok   lint warns on an unread unbulleted option-shaped line and fails a bulleted one")

for bad in ("  - X — orphan\n", "  - A — alone\n", "  - A — first\n  - C — gap\n", choices + "  - X — extra\n"):
    text = "- **D1 — Pick one.**\n" + bad + tail
    for strict in (False, True):
        errors, _ = m.lint(text, strict=strict)
        assert any("option-shaped line is not read" in e for e in errors), (bad, errors)
text = "- **D1 — Pick one.**\n  ➤ Recommended: A\n  - X — swallowed by the recommendation\n\n  ➤ Answer:\n"
assert any("option-shaped line is not read" in e for e in m.lint(text)[0])
print("  ok   lint errors on orphan, singleton, skipped and extra letters in both modes")

text = "- **D1 — Pick one.**\n" + choices + tail
original = m.decision_html
for replacement in ("", '<button data-letter="X"></button>'):
    with patch.object(m, "decision_html", return_value=replacement):
        assert any("parsed options and drawn buttons disagree" in e for e in m.lint(text)[0])
with patch.object(m, "decision_html", side_effect=lambda it, ctx: original(it, ctx).replace('data-letter="B"', 'data-letter="C"')):
    assert any("parsed options and drawn buttons disagree" in e for e in m.lint(text, strict=True)[0])
print("  ok   lint errors when the actual renderer loses, adds or changes buttons")
with patch.object(m, "local_href", side_effect=AssertionError("lint resolved a local file")):
    assert not m.lint(text.replace("Pick one.", "Pick [one](/srv/design/context.md)."))[0]
assert "source_only" not in m.LINK_SURFACE
print("  ok   lint counts buttons without opening local link targets or changing later renders")
PY

CHROME="$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; print(L("m", sys.argv[1]).load_module().chrome_path() or "")' "$B/keel" 2>/dev/null)"
# A question with fenced source and code in its options. The selected row changes its text colour;
# source must retain a readable pair, including while that question has the keyboard cursor.
cat > "$T/code.md" <<'EOF'
# Source in a question

- **D1 — Which command keeps the source readable?**

  ```sh
regatta check
  ```

  - A — keep `regatta check` as the command and inspect the whole source block
  - B — use `regatta help` before the next pass

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:
EOF
"$B/keel" build "$T/code.md" -o "$T/code.html" > /dev/null
has "$T/code.html" 'data-shape="new" data-tier="safe"' "the source case is selectable, not an older pre-filled question"
has "$T/code.html" '<code>regatta check</code></pre>' "fenced source renders inside the question through render_md"
has "$T/code.html" '<span class="ot">keep <code>regatta check</code>' "inline source renders inside an option"
has "$T/code.html" '.dq code, .dq pre { color: var(--ink); background: var(--wash); }' "source carries a text/surface pair independent of the selected row"

echo "options written only as a table's rows (keel-table-options S1)"
python3 - "$B/keel" "$T/table-options" <<'PY' || fails=$((fails+1))
import contextlib, io, json, os, subprocess, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

m = SourceFileLoader("table_options", sys.argv[1]).load_module()
bad = 0


def ok(got, why, seen=""):
    global bad
    bad += not got
    print("  ok   " + why if got else "  FAIL %s: %s" % (why, seen))


def ids(text):
    return [i for i, _ in m.table_options(text)]


def quietly(call):
    """(what call returned or the Stop it raised, what it printed)"""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            r = call()
        except m.Stop as e:
            r = e
    return r, out.getvalue()


head = "# fixture\n\nText above.\n\n"
dash = "| Option | Gets | Trade-off |\n| --- | --- | --- |\n| A — hidden prompt | no order trap | a keystroke |\n| B — clipboard | today's flow | an order trap |\n"
bare = "| Option | What it does |\n| --- | --- |\n| A | judge every entry |\n| B | leave the old ones |\n"
end = "\n### After\n\nText below.\n"
bullets = "  - A — one\n  - B — two\n"


def item(body, n=1, answer="  ➤ Answer:\n"):
    return "- **D%d — which road**\n\n%s\n  Reversible: yes\n\n  ➤ Recommended: A\n\n%s\n" % (n, body, answer)


def indented(t):
    return "".join("  " + l + "\n" for l in t.splitlines())


# the design folder's fixtures by their names there; f1 is the layout the owner met
f1 = head + "- **D1 — where the value comes from**\n\n" + dash + "\nReversible: yes\n➤ Recommended: A — the order people take\n" + end
f2 = head + item(indented(bare)) + end
f5 = head + "- **D1 — which road**\n\nReversible: yes\n➤ Recommended: A\n\n" + dash + end
f7 = (head + "```\n" + item(indented(dash), 9) + "```\n\n" + item(bullets + "\n" + indented(bare)) + item(indented(dash), 2)
      + item(indented(dash), 3, "  ➤ Answer:\n  A\n") + "## Open feedback\n")
f8 = f1.replace(end, "\n> **Applied.** The fix round took A.\n" + end)
docs = Path(sys.argv[2]) / "docs"
docs.mkdir(parents=True)
files = {}
for name, text in (("f1", f1), ("f2", f2), ("f5", f5), ("f7", f7), ("f8", f8)):
    files[name] = docs / (name + ".md")
    files[name].write_text(text)
git = lambda *a: subprocess.run(("git", "-C", sys.argv[2]) + a, check=True, capture_output=True)
subprocess.run(["git", "init", "-q", sys.argv[2]], check=True)
git("checkout", "-qb", "claude/tables")
git("add", ".")
git("commit", "-qm", "fixtures")
git("remote", "add", "origin", "https://github.com/acme/tables.git")
git("update-ref", "refs/remotes/origin/claude/tables", "HEAD")

# --- the refusal, on each road
for name, iid, at in (("f1", "D1", 7), ("f2", "D1", 7), ("f5", "D1", 10), ("f7", "D2", 39)):
    text, p = files[name].read_text(), files[name]
    row = text.split("\n")[at - 1].strip()
    errors = [e for e in m.lint(text)[0] if "only a table's rows" in e]
    ok(row.startswith("| Option") and len(errors) == 1 and errors[0].startswith("%s (line %d): " % (iid, at)) and "`- A — …` bullets" in errors[0],
       "%s: lint names %s, the table's line and the fix, once" % (name, iid), errors)
    r = subprocess.run([sys.executable, sys.argv[1], "line", str(p)], capture_output=True, text=True)
    ok(r.returncode and not r.stdout and "keel line: no line" in r.stderr and "%s (line %d)" % (iid, at) in r.stderr and "bullets" in r.stderr,
       "%s: keel line prints no line and says why" % name, (r.returncode, r.stdout, r.stderr))
    ok(subprocess.run([sys.executable, sys.argv[1], "lint", str(p)], capture_output=True).returncode == 1, "%s: keel lint exits 1" % name)
ok(ids(f7) == ["D2"], "f7: the fenced example, the bulleted item with its table and the answered item are quiet", ids(f7))
ok(not ids(f8) and not m.lint(f8)[0] and not m.blank_refusal(f8, "f8"), "f8: an item settled by a reply is quiet", m.lint(f8)[0])
ok("scaffold blank" in m.blank_refusal(f1 + "\n<fill: x>\n", "f1"), "a scaffold blank is still the first thing refused")

# --- which tables count
both = "| Both | the two at once |\n"
ok(ids(f1.replace("an order trap |\n", "an order trap |\n" + both)) == ["D1"], "dash rows with a third row `Both` are refused")
ok(ids(head + item(indented(bare + both))) == ["D1"], "bare rows with a third row `Both` are refused")
ok(ids(head + item(indented("| | Rate |\n| --- | --- |\n| A | 10 |\n| B | 20 |\n"))) == ["D1"], "rows A and B that hold no options are refused too (chosen)")
ok(ids(head + item(indented(bare.replace("| A |", "| **A** |").replace("| B |", "| `B` |")))) == ["D1"], "a letter in bold or code still leads its row")
for body, why in ((bare.replace("| B |", "| C |"), "A then C"), (bare.replace("| B |", "| Both |"), "one lettered row"),
                  (bare.replace("| A |", "| A-B test |"), "a word that starts with A"), (bare.replace("| --- | --- |\n", ""), "no rule row")):
    ok(not ids(head + item(indented(body))), "quiet: a table of %s" % why)
noans = head + "- **D1 — which road**\n\nReversible: yes\n➤ Recommended: A\n\n"
ok(not ids(noans + "The doc goes on.\n\n" + bare), "no Answer line: the doc's own table after a paragraph is quiet")
ok(not ids(noans + "- another point\n\n" + indented(bare)), "…and one indented under another list item")
ok(not ids(noans + "## Next\n\n" + bare), "…and one under the next heading")
ok(ids(noans + "  Why: the order.\n\n" + indented(bare)) == ["D1"], "…while one indented under the item is refused")
ok(ids(noans.replace("Recommended: A\n\n", "Recommended: A\n") + bare) == ["D1"], "…and one right under the Recommended line")
norec = head + "- **D1 — keep the cache.** We keep it.\n\n"
ok(not ids(norec + "The doc goes on.\n\n" + bare), "no Recommended line either: a table after the doc's own paragraph is quiet")
ok(ids(norec + bare) == ids(norec + "  Context.\n\n" + indented(bare)) == ["D1"], "…while one right under the item, or indented in it, is refused")
for below, why in (("- **D2 — which road**\n" + bullets + "\n" + indented(bare) + "\n  ➤ Recommended: A\n\n  ➤ Answer:\n  A\n", "decision"),
                   ("## Next\n\n" + bare, "heading"), ("- another point\n\n" + bare, "list item"),
                   ("- another point\n\n" + indented(bare), "list item's own table")):
    ok(not ids(norec[:-1] + below), "…and with no blank line before the next %s, its table is not the item's" % why, ids(norec[:-1] + below))
loose = item("  - A — one\n\n  - B — two\n\n" + indented(bare))
ok("no blank line between" in (m.blank_refusal(loose, "d") or ""), "bullets keel cannot read as one run, over a table: the refusal says what a run is")
ok(not ids(noans.replace("Reversible", bullets + "\nReversible") + bare), "an item with an option run is never refused, whatever follows it")
ok(m.options_refusal(f2 + item(indented(bare)), "twice") is None, "a doc parse refuses (an id twice) stays parse's to report")

# --- the page, by the checkpoint hook's road: a stand-in CLI that must not run
cli, ran = docs.parent / "spacesheep", docs.parent / "ran"
cli.write_text('#!/bin/sh\necho "$@" >> "%s"\nexit 1\n' % ran)
cli.chmod(0o755)
r = subprocess.run([sys.executable, sys.argv[1], "sheep", "--hook", str(files["f1"])], capture_output=True, text=True,
                   env=dict(os.environ, MEMO_SHEEP_BIN=str(cli), SPACESHEEP_KEY="ss_test"))
row = json.loads(r.stdout or "{}")
ok(r.returncode == 0 and "f1.md: not handed over or redeployed" in row.get("error", "") and not row.get("url")
   and all(w in row["error"][:120] for w in ("D1 (line 7)", "bullets", "commit")),
   "the deploy hook's row carries the refusal as its error, item, line and fix inside the 120 characters its note keeps", (r.stdout, r.stderr))
note = m.options_refusal(head + "".join(item(indented(dash), n) for n in range(10, 15)), "docs/five.md", "sheep")
ok(all(w in note[:120] for w in ("D10 (line 7) and 4 more", "bullets, then commit")) and "D14 (line" in note, "…five items too: the first and a count, the rest after the cut", note)
ok(not ran.exists(), "…and nothing is deployed", ran.exists() and ran.read_text())

# --- the Stop hooks' line check: the action leads, for the hooks wrap it in an order to paste keel line's line
plan = {"path": files["f1"], "owed": {}, "name": "f1.md"}
found = m.line_findings("[f1.md](%s#L1)" % files["f1"], files["f1"], plan)
ok(len(found) == 1 and found[0].startswith("first rewrite the options of D1 (line 7)") and "bullets" in found[0]
   and found[0].index("commit") < found[0].index("run `keel line`"), "line_findings says to rewrite, commit, then run keel line", found)

# --- answering stays possible, and the two callers that refuse a blank alone are as they were
saved = m.merge(f1, {"items": {"D1": "A"}})[0]
item1 = m.parse(saved)[1][0]
ok((item1["answer"] or "").strip() == "A" and not ids(saved) and not m.lint(saved)[0], "a Save into f1 is taken, and lint is then quiet", saved)
rc, said = quietly(lambda: m.yolo(str(files["f1"]), dry=True))
ok(rc == 0 and "D1" in said and "stopped" not in said, "yolo takes f1's pick, as before", (rc, said))
st, _ = quietly(lambda: m.stand_status(str(files["f1"]), fetch_first=False))
ok("has no link" in str(st) and "table" not in str(st).replace("claude/tables", ""), "stand on f1 (no Answer line to link) says so, as before", st)
st, _ = quietly(lambda: m.stand_status(str(files["f2"]), fetch_first=False))
ok(isinstance(st, dict) and st["verdict"] == "stands-at" and st["standable"] == ["D1"], "stand gives f2 its own verdict, as before", st)

print("keel options: the table's rows rewritten as bullets (keel-table-options S2)")
f3 = head + item("  | Option |\n  | --- |\n  | A — fast |\n  | B — safe |\n  | C — leave it |\n").replace("Recommended: A", "Recommended: B") + end
outcome = "| Option | Gets | Costs or risks | Outcome when |\n| --- | --- | --- | --- |\n| A — fast | one loop | a wrong guess | at the landing |\n| B — safe | nothing new | a week | never |\n"
f4 = head + item(indented(outcome)) + end
f6 = head + item(indented("| Option | Where it runs |\n| --- | --- |\n| A — fast | on the laptop |\n| B — safe | on a node |\n") + "\n"
                 + indented(outcome.replace("A — fast", "A").replace("B — safe", "B"))) + end


def cli(p, *flags):
    r = subprocess.run([sys.executable, sys.argv[1], "options", str(p)] + list(flags), capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def picks(text, iid):
    lines, items, _ = m.parse(text)
    it = next(i for i in items if i["id"] == iid)
    return [l for l, _ in it["options"]], m.item_pick_of(it), it


for name, text, iid, letters, warns in (("f1", f1, "D1", "AB", 1), ("f2", f2, "D1", "AB", 1), ("f3", f3, "D1", "ABC", 1), ("f4", f4, "D1", "AB", 0),
                                        ("f6", f6, "D1", "AB", 0), ("f7", f7, "D2", "AB", 2)):
    p = docs / (name + "-rw.md")
    p.write_text(text)
    rc, said = cli(p)
    ok(rc == 0 and "+" in said and "would be bullets" in said and p.read_text() == text, "%s: without --write the change is printed, nothing written" % name, (rc, said))
    ok(all("keel options %s --write`" % p in t for t in (m.blank_refusal(text, str(p)), m.lint(text, path=p)[0][0])), "…the refusal and lint name the verb")
    rc, said = cli(p, "--write")
    new = p.read_text()
    errors, warnings = m.lint(new)
    ok(rc == 0 and picks(new, iid)[0] == list(letters) and not errors and not ids(new) and m.blank_refusal(new, name) is None,
       "%s: --write gives %s its options, and lint and keel line take the doc" % (name, iid), (rc, said, errors))
    ok(sum("trade-offs table" in w for w in warnings) == warns, "…with %d trade-offs warnings" % warns, warnings)
    ok(cli(p, "--write")[0] == 0 and p.read_text() == new, "…and a second run changes nothing")
new1, new3, new4, new7 = ((docs / (n + "-rw.md")).read_text() for n in ("f1", "f3", "f4", "f7"))
ok("- A — hidden prompt\n- B — clipboard\n\n| Option | Gets | Trade-off |\n| --- | --- | --- |\n| A | no order trap | a keystroke |\n" in new1,
   "a dash table's words move into the bullets, its rows keep the letter", new1)
ok((docs / "f2-rw.md").read_text() == f2.replace(indented(bare), "  - A — judge every entry\n  - B — leave the old ones\n\n" + indented(bare)),
   "a bare table's second cells are copied, the table kept whole")
ok("|" not in new3 and "  - C — leave it\n\n  Reversible: yes" in new3, "a one-column table goes", new3)
ok(new7.replace("  - A — hidden prompt\n  - B — clipboard\n\n", "", 1).replace("| A | no order", "| A — hidden prompt | no order", 1)
   .replace("| B | today", "| B — clipboard | today", 1) == f7, "f7: nothing but D2's table changed, the fence and the answered item neither", new7)
ok(all(m.options_rewrite(f3.replace("| Option |", "| %s |" % h))[1] for h in ("", "Choices", "**Road**")), "…its head an option word or empty")
tight = m.options_rewrite(f3.replace("leave it |\n\n", "leave it |\n"))[0]
ok("  - C — leave it\n\n  Reversible: yes" in tight, "a line right under a one-column table is kept out of the last option", tight)

# --- left alone, each with its reason, on the verb and in the refusal
one = "| %s |\n| --- |\n| A — fast |\n| B — safe |\n"
two = lambda head2, a="10", b="20": head + item(indented("| Option | %s |\n| --- | --- |\n| A | %s |\n| B | %s |\n" % (head2, a, b)))
for name, text, why in (
        ("f5", f5, "under the Recommended line"), ("old", norec + bare, "no Recommended line"),
        ("gets", two("Gets", "a loop", "nothing"), "head, `Gets`, does not say"), ("effect", two("Effect", "faster", "none"), "head, `Effect`, does not say"),
        ("unit", two("Latency", "10 ms", "20 ms"), "head, `Latency`, does not say"),
        ("count", two("Count", "ten runs", "two runs"), "head, `Count`, does not say"),
        ("when", two("When", "tonight", "never"), "head, `When`, does not say"),
        ("context", head + item(indented(bare.replace("What it does", "Who runs it") + "\n" + dash)), "head, `Who runs it`, does not say"),
        ("chore", two("What the owner does", "nothing", "logs in"), "does not say it names"), ("happens", two("What happens", "faster", "none"), "does not say it names"),
        ("two", head + item(indented(bare + "\n" + dash)), "a second table names options too"),
        ("twobold", head + item(indented(bare + "\n" + dash.replace("| A —", "| **A** —").replace("| B —", "| **B** —"))), "a second table names options too"),
        ("twobare", head + item(indented(bare + "\n" + bare.replace("What it does", "Option"))), "a second table names options too"),
        ("more", head + item(indented(dash + "\n" + bare + "| C | wait |\n")), "a second table names options too"),
        ("rec", head + item(indented(dash)).replace("Recommended: A", "Recommended: C"), "names C, which the table does not hold"),
        ("either", head + item(indented(dash)).replace("Recommended: A", "Recommended: A or C"), "names C, which"),
        ("else", head + item(indented(dash)).replace("Recommended: A", "Recommended: A if S1 holds, else **C**"), "names C, which"),
        ("elses", head + item(indented(dash)).replace("Recommended: A", "Recommended: A if S1 holds, else C's road"), "names C, which"),
        ("option", head + item(indented(dash)).replace("Recommended: A", "Recommended: _Option C_"), "names C, which"),
        ("above", head + item(indented("| Option | Gets |\n| --- | --- |\n| C — wait | a day |\n| A — fast | one loop |\n| B — safe | none |\n\n" + bare)), "a second table names options too"),
        ("below", f1.replace(end, "\n| Option | Gets |\n| --- | --- |\n| C — wait | a day |\n" + end), "a second table names options too"),
        ("span", head + item(indented("| Option | Gets | Cost |\n| --- | --- | --- |\n| A — `a|b` | one |\n| B — `c|d` | two |\n")), "half a code span"),
        ("span2", head + item(indented("| Option | Gets | Cost |\n| --- | --- | --- |\n| A — ``a|b`` | one |\n| B — ``c|d`` | two |\n")), "half a code span"),
        ("split", head + item(indented(dash + "\n| C — wait | none | none |\n")), "a second table names options too, or a row is cut off"),
        ("splitbare", head + item(indented(bare + "\n| C | wait |\n| D | never |\n")), "a second table names options too, or a row is cut off"),
        ("comment", head + item(indented(dash + "<!-- x -->\n| C — wait | none | none |\n")), "a second table names options too, or a row is cut off"),
        ("glued", head + item(indented(bare + "C | wait a week\n")), "holds a pipe as a row does"),
        ("gluedboth", head + item(indented(dash + "Both | the two | more\n")), "holds a pipe as a row does"),
        ("splitboth", head + item(indented(dash + "\n| Both | the two | more |\n")), "a second table names options too, or a row is cut off"),
        ("splitcolon", head + item(indented(bare + "\n| C: wait | a week |\n")), "a second table names options too, or a row is cut off"),
        ("splitopen", head + item(indented(bare + "\nC | wait a week\n")), "holds a pipe as a row does"),
        ("openlater", head + item(indented(dash + "\n" + bare + "C | wait\n")), "holds a pipe as a row does"),
        ("ownhead", head + item("  | C — wait a week |\n  | --- |\n  | A — go |\n  | B — stop |\n\n"), "own head names options too"),
        ("prose", head + item(indented(dash + "\nThe log prints ok | fail.\n")), "holds a pipe as a row does, in no table"),
        ("headrow", head + item(indented(dash + "\n| C — wait | none | none |\n| --- | --- | --- |\n")), "a second table names options too"),
        ("gluedspan", head + item(indented(dash + "C: wait a week, by `a|b` road\n")), "right under the table, holds a pipe"),
        ("gluedctx", head + item(indented(dash + "\n| P | Repo |\n| --- | --- |\n| P359 | film |\nC: wait, by `a|b` road\n")), "holds a pipe as a row does, in no table"),
        ("belowcut", f1.replace(end, "\n| C — wait | a day | none |\n" + end), "or a row is cut off its table"),
        ("belowboth", f1.replace(end, "\n| Both | the two | more |\n" + end), "or a row is cut off its table"),
        ("belowopen", f1.replace(end, "\n  C | wait a week\n" + end), "holds a pipe as a row does, in no table"),
        ("belowhand", f1.replace(end, "\n  C — wait a week\n" + end), "written as an option already"),
        ("cutanswer", head + item(indented(dash)).replace("Recommended: A\n", "Recommended: A\n\n  | C — wait | a day | none |\n"), "or a row is cut off its table"),
        ("set", head + item(indented(dash)).replace("Recommended: A", "Recommended: A + C").replace("  Reversible", "  Pick: any\n  Reversible"), "names C, which"),
        ("digits", two("What it does"), "no words beside it"), ("alone", head + item("  | Option |\n  | --- |\n  | A |\n  | B |\n"), "no words beside it"),
        ("pipe", head + item(indented(dash.replace("a keystroke |", "").replace("no order trap", "no \\| trap"))), "escaped pipe"),
        ("ragged", head + item(indented(dash.replace(" a keystroke |", ""))), "cell count differs"),
        ("both", head + item(indented(dash + "| Both | the two | more |\n")), "no letter leads its row `Both`"),
        ("bold", head + item(indented(dash.replace("A — hidden prompt", "**A — hidden prompt**"))), "bold, code or a link"),
        ("mixed", head + item(indented(dash.replace("A — hidden prompt", "A"))), "others the letter alone"),
        ("headwords", head + item(indented(one % "Which store, given the 50 GB limit")), "head, `Which store, given the 50 GB limit`, holds words"),
        ("headcolon", head + item(indented(one % "C: wait a week")), "head, `C: wait a week`, holds words"),
        ("loose", head + loose, "written as an option already")):
    p = docs / (name + "-left.md")
    p.write_text(text)
    rc, said = cli(p, "--write")
    ok(rc == 1 and why in said and p.read_text() == text, "left alone: %s" % why, (rc, said))
    ok(why in m.blank_refusal(text, "d") and "--write" not in m.blank_refusal(text, "d") and why in m.lint(text)[0][0], "…and the refusal and lint give that reason, not the verb")
for over, why in ((bare, "one that says what each does"), (bare.replace("| A |", "| **A** |").replace("| B |", "| `B` |"), "one led by bold and code letters"),
                  (bare.replace("| A |", "| Neither | today |\n| A |"), "one whose first row no letter leads")):
    got, done, _ = m.options_rewrite(head + item(indented(dash + "\n" + over)))
    ok(done and picks(got, "D1")[2]["options"] == [("A", "hidden prompt"), ("B", "clipboard")] and indented(over) in got, "a dash table over %s is taken" % why, got)
got, done, _ = m.options_rewrite(head + item(indented(dash + "\n| P | Repo |\n| --- | --- |\n| P359 | film |\n")) + end)
ok(done and picks(got, "D1")[0] == ["A", "B"], "a second table headed by some other capital names no option", got)
got, done, _ = m.options_rewrite(head + item(indented(dash + "\nBoth read `a | b` first.\n")) + end)
ok(done and picks(got, "D1")[0] == ["A", "B"], "prose whose only pipe is in a code span is no row", got)
got, done, _ = m.options_rewrite(f1.replace(end, "\nC | wait is what the doc's own prose says.\n" + end))
ok(done and picks(got, "D1")[0] == ["A", "B"], "with no Answer line, the doc's own prose below the item is not read", got)
got, done, _ = m.options_rewrite(head + item(indented(dash)).replace("Recommended: A", "Recommended: I would take A, then E-mail D3's owner and D'Arcy") + end)
ok(done and picks(got, "D1")[0] == ["A", "B"], "an author's own `I`, a hyphened word and an item's id are no option's letter", got)
spaced = docs / "a b.md"
spaced.write_text(f1)
found = m.line_findings("", spaced, dict(plan, path=spaced))[0]
ok("options '%s' --write`" % spaced in found and "`keel options" not in found, "the Stop text's command holds the doc's whole path, quoted, and keel's own", found)
mixed = f2.replace(end, "") + item(indented(dash + "| Both | the two | more |\n"), 2) + end
got, done, left = m.options_rewrite(mixed)
ok([d[0] for d in done] == ["D1"] and [l[0] for l in left] == ["D2"] and ids(got) == ["D2"], "one item rewritten, the other left", (done, left))
note = m.options_refusal(mixed, "docs/two.md", "sheep")
ok(all(w in note[:120] for w in ("D1 (line 7) and 1 more", "keel options", "then commit")) and "D2 by hand: no letter" in note, "…and the page's note names both", note)
ok("%s options docs/two.md --write`, which rewrites D1 " % m.keel_cmd() in note, "…and, past what a note keeps, keel's own path for the command", note)
note = m.options_refusal(f2.replace(end, "").replace(indented(bare), indented(dash + "| Both | the two | more |\n")) + item(indented(dash), 2) + end, "docs/two.md", "sheep")
ok("D2 (line " in note[:20] and "D1 by hand: no letter" in note, "…leading with the one the verb takes", note)

# --- the judge: keel's own readers must take the result, or the bytes stay
p, was = docs / "judged.md", (f4 + "\u00e9").encode("utf-8")
p.write_bytes(was)
own = m.parse


def rereads(change):
    """parse, with `change` made to what it reads of the rewritten text"""
    def stub(text):
        got = own(text)
        if "  - A — fast" in text:
            change(got[1][0])
        return got
    return stub


def refuses(it):
    raise m.Stop("no")


for name, stub, why in (("option_errors", lambda *a, **k: ["no"], "option_errors refuses"),
                        ("parse", rereads(lambda it: it.update(title="x")), "whose title parse reads otherwise"),
                        ("parse", rereads(lambda it: it["options"].pop()), "of which parse reads fewer letters"),
                        ("parse", rereads(refuses), "parse refuses")):
    real, drawn = getattr(m, name), m.option_errors
    setattr(m, name, stub)
    m.option_errors = stub if name == "option_errors" else lambda *a, **k: []
    rc, said = quietly(lambda: m.options_cmd(p, True))
    setattr(m, name, real)
    m.option_errors = drawn
    ok(rc == 1 and "would not read" in said and p.read_bytes() == was, "a rewrite %s leaves the file's bytes" % why, (rc, said))
first = item(indented(dash))
ok(m.options_judged(first + item(bullets, 2), m.options_rewrite(first)[0] + item(bullets, 2), "D1", ["A", "B"])
   and not m.options_judged(first + item(bullets, 2), m.options_rewrite(first)[0] + item(bullets.replace("two", "2"), 2), "D1", ["A", "B"]),
   "the judge refuses a text in which another item changed")
p.write_bytes(f4.replace("\n", "\r\n").encode("utf-8"))
ok(cli(p, "--write")[0] == 0 and p.read_bytes() == new4.replace("\n", "\r\n").encode("utf-8"), "a file's CRLF line endings are kept")
was = f4.encode("utf-8").replace(b"\n", b"\r\n", 1)
p.write_bytes(was)
rc, said = cli(p, "--write")
ok(rc == 1 and "mixes line endings" in said and p.read_bytes() == was, "…and a file that mixes them is left, with why", (rc, said))

# --- Saves on the rewritten doc: each order reads as the pick, nothing reopened (issue [keel-row-note-pick-case])
for name, text in (("f1", new1), ("f4", new4)):
    lines = text.split("\n")
    at = next(k for k, l in enumerate(lines) if l.strip().startswith("| B |"))
    why = {"at": at, "quote": lines[at].strip(), "text": "why so", "row": "B"}
    save = lambda t, pick, notes=(): m.merge(t, {"items": {"D1": pick} if pick else {}, "comments": list(notes), "feedback": ""})
    alone, one, both = save(text, "B"), save(text, "", [why]), save(text, "B", [why])
    two_ = save(one[0], "B")
    again = save(two_[0], "A")
    for (out, rep), want, noted, said in ((alone, "B", 0, "a pick alone"), (two_, "B", 1, "a row's note, then a pick"), (both, "B", 1, "both in one Save"),
                                          (again, "A", 1, "a second pick")):
        ok(picks(out, "D1")[1] == ("letter", want) and not rep["reopened"] and out.count("why so") == noted, "%s: %s reads %s" % (name, said, want), (rep, out))
raise SystemExit(bool(bad))
PY

echo "pick-any: the renderer and S2's reader"
python3 - "$B/keel" "$T" <<'PY' || fails=$((fails+1))
import json, re, sys
from html.parser import HTMLParser
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

loader = SourceFileLoader("any_page", sys.argv[1])
m = module_from_spec(spec_from_loader(loader.name, loader))
sys.modules[loader.name] = m
loader.exec_module(m)
t = Path(sys.argv[2])
def item(n, mark="", rec="B", rev="yes", answer="", trade=True):
    rows = "\n  | | Gets | Outcome when |\n  | --- | --- | --- |\n" + "".join(
        "  | %s | one suite | tonight |\n" % l for l in "ABCD") if trade else ""
    return ("- **D%d — Which suites?**\n" % n + "".join("  - %s — suite %s\n" % (l, l) for l in "ABCD")
            + rows + "\n" + ("  Pick: %s\n" % mark if mark else "") + "  Reversible: %s\n\n" % rev
            + "  ➤ Recommended: %s\n\n  ➤ Answer:\n" % rec + ("  %s\n" % answer if answer else "") + "\n")

text = "# Answer shapes\n\n" + item(1) + item(2, "any", "A + C") + item(3, "any", "none", "no", trade=False) + item(4)
# A missing set stops yolo for its whole doc; a separate fixture keeps it out of the ordinary mode cases.
(t / "any.md").write_text(text)
(t / "any.html").write_text(m.build(text, "any.md", draw=False))
bad = "# No recommended set\n\n" + item(1, "any", "author leaves it to you") + item(2, "any", "A + C")
(t / "no-set.html").write_text(m.build(bad, "no-set.md", draw=False))

class Rows(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.buttons, self.picked, self.flags, self.boxes = [], [], [], 0
        self.feed(markup)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "button" and "opt" in a.get("class", "").split():
            letter = a.get("data-letter", "none")
            self.buttons.append(letter)
            if "pick" in a.get("class", "").split(): self.picked.append(letter)
            if "rec" in a.get("class", "").split(): self.flags.append(letter)
        if a.get("class") == "box": self.boxes += 1

for answer in ("", "C + A", "a, c", "A and C, please", "none of these", "= recommended",
               "= recommended (accept all)", "Relayed from helper (chat, 2026-12-04): A + C — session s-1",
               "A + A", "AC", "A + C but only after testing"):
    lines, items, _ = m.parse(item(2, "any", "A + C", answer=answer))
    it = items[0]
    ctx = {"lines": lines, "anchors": {}}
    markup = m.decision_html(it, ctx)
    rows = Rows(markup)
    cls, value = m.item_pick_of(it)
    expected = ["A", "C"] if cls == "recommended" else ["none"] if value == "none" else m.set_letters(value) if cls == "set" else []
    assert rows.picked == expected, (answer, rows.picked, expected)
    assert rows.buttons == list("ABCD") + ["none"] and rows.boxes == 5
    assert rows.flags == ["A", "C"]
    assert 'title="Ticked"' in markup if expected else 'title="Ticked"' not in markup
    assert 'data-none="1" data-letter' not in markup
    assert ctx["note_at"][it["id"]] is None and "note_at" not in it and it["start"] not in ctx["anchors"]   # title-only: no body note
print("  ok   full S2 grammar renders as classified: sets, none, markers and relays; refusals stay words")
later = item(2, "any", "A + C").replace("  Pick: any", "  If A needs details:\n  - A — a detail\n  - B — another detail\n\n  Pick: any")
lines, items, _ = m.parse(later)
assert len(m.option_runs(m.item_option_lines(items[0], lines))) == 2   # a real second run, or the case cannot fail
assert Rows(m.decision_html(items[0], {"lines": lines, "anchors": {}})).buttons == list("ABCD") + ["none"]
errs, _ = m.lint(later, strict=True)
assert not [e for e in errs if "disagree" in e], errs
print("  ok   a later option run is context: it cannot duplicate letters or add an unlisted set member")
assert m.PAGE_FMT == 31
lines, items, _ = m.parse(item(3, "any", "none", answer="= recommended"))
assert Rows(m.decision_html(items[0], {"lines": lines, "anchors": {}})).flags == ["none"]
# A title-only decision's note goes to Open feedback through real merge, as before S3, and the pick stays.
out, rep = m.merge(text, {"items": {"D4": "B"}, "comments": [{"at": m.parse(text)[1][3]["start"],
    "quote": "- **D4 — Which suites?**", "text": "keep a failed run for 90"}], "feedback": ""})
assert m.parse(out)[1][3]["answer"] == "B" and not rep["reopened"] and rep["notes_to_feedback"] == 1
assert out.index("keep a failed run for 90") > out.index("## Open feedback")
# A wrapped question takes its note under its last line, whole; the page names that line.
wrapped = item(1).replace("- **D1 — Which suites?**\n", "- **D1 — Which suites?** The question runs on a line\n  that wraps here.\n")
lines, items, _ = m.parse(wrapped)
page = m.build(wrapped, "w.md", draw=False)
data = json.loads(re.search(r"<script>window\.MEMO = (.*?);</script>", page, re.S).group(1).replace("<\\/", "</"))
assert data["items"][0]["noteAt"] == items[0]["start"] + 1 and data["items"][0]["noteDoc"], data["items"][0]
out, rep = m.merge(wrapped, {"items": {}, "comments": [{"at": items[0]["start"] + 1, "quote": "that wraps here.",
    "text": "a title note"}], "feedback": ""})
assert "runs on a line\n  that wraps here.\n\n  **" in out and rep["notes"] == 1, out
# A mark written after the Recommended line is read by S2 and drawn nowhere.
late = item(2, "", "A + C").replace("  ➤ Recommended: A + C\n", "  ➤ Recommended: A + C\n\n  Pick: any\n")
lines, items, _ = m.parse(late)
assert items[0]["pick_mode"] == "any" and "Pick: any" not in m.decision_html(items[0], {"lines": lines, "anchors": {}})
# A reason after the recommended set shows on the card, as a pick-one's does; the bare set leaves it to the flags.
for rec_, shown in (("A + C — both cheap, D later", True), ("A + C", False), ("none: nothing pays", True)):
    lines, items, _ = m.parse(item(2, "any", rec_))
    out_ = m.decision_html(items[0], {"lines": lines, "anchors": {}})
    assert ("Recommended:" in out_) is shown and (not shown or rec_.split(" ", 3)[-1] in out_), (rec_, shown)
# Out-of-order item (D4 after D5) holding a relayed owner answer beside a later item (D9) under `###` headings:
# the relayed owner answer renders picked on its button, keeps the free-text box empty, and stays byte for byte on merge.
relayed_val = "Relayed from Sam (Sam, chat, 2026-12-05): A"
oo_doc = """# Out-of-order test

## Decisions

- **D5 — Earlier item**
  - A — keep
  - B — change

  Reversible: yes

  ➤ Recommended: B

  ➤ Answer:
  Relayed from Sam (Sam, chat, 2026-12-13): B

### Redesign? — first round

- **D4 — Redesign? first topic**
  - A — split and redo
  - B — continue one more cap

  Reversible: no

  ➤ Recommended: A

  ➤ Answer:
  Relayed from Sam (Sam, chat, 2026-12-05): A

### Redesign? — second round

- **D9 — Redesign? second topic**
  - A — split and redo
  - B — continue one more cap

  Reversible: no

  ➤ Answer:

## Open feedback
"""
oo_lines, oo_items, _ = m.parse(oo_doc)
assert [x["id"] for x in oo_items] == ["D5", "D4", "D9"], [x["id"] for x in oo_items]
d4_card = m.decision_html(oo_items[1], {"lines": oo_lines, "anchors": {}})
assert Rows(d4_card).picked == ["A"], d4_card
assert 'data-picked="A"' in d4_card and 'data-answer="Relayed from Sam (Sam, chat, 2026-12-05): A"' in d4_card
assert '<textarea id="free-D4" rows="2" placeholder="In your words — instead of a letter" title="Your answer to D4, in your words"></textarea>' in d4_card
d4_old = oo_doc.replace("  ➤ Recommended: A\n\n  ➤ Answer:\n  " + relayed_val,
                        "  ➤ Answer:\n  Relayed from Sam (Sam, chat, 2026-12-19): A")
d4o_lines, d4o_items, _ = m.parse(d4_old)
assert m.choice_open(d4o_items[1]) and Rows(m.decision_html(d4o_items[1], {"lines": d4o_lines, "anchors": {}})).picked == ["A"]
# a skipper's relay keeps its words on the card, on both shapes: who answered stays in sight
own_taken = m.taken_answer
m.taken_answer = lambda a: "(skipper," in (a or "")
for doc_ in (oo_doc, d4_old):
    sk_lines, sk_items, _ = m.parse(doc_.replace("(Sam, chat, 2026-12-05): A", "(skipper, 2026-12-05): A")
                                    .replace("(Sam, chat, 2026-12-19): A", "(skipper, 2026-12-19): A"))
    sk_card = m.decision_html(sk_items[1], {"lines": sk_lines, "anchors": {}})
    assert not Rows(sk_card).picked and "data-picked" not in sk_card and "(skipper, 2026-12-" in sk_card.split("<textarea", 1)[1], sk_card
m.taken_answer = own_taken
page_oo = m.render_form(oo_doc, "oo.md", post="/save", draw=False)[0]
assert 'id="card-D4"' in page_oo and 'id="card-D9"' in page_oo and page_oo.index('id="card-D4"') < page_oo.index('id="card-D9"')
merged_oo, rep_oo = m.merge(oo_doc, {"items": {"D5": "Relayed from Sam (Sam, chat, 2026-12-13): B",
                                               "D4": relayed_val, "D9": "A"}, "comments": [], "feedback": ""})
assert rep_oo["changed"] == ["D9"] and set(rep_oo["unchanged"]) == {"D5", "D4"} and not rep_oo["reopened"], rep_oo
oo_after = {x["id"]: x["answer"] for x in m.parse(merged_oo)[1]}
assert oo_after["D4"] == relayed_val and oo_after["D9"] == "A", oo_after
print("  ok   format 25; none recommended is flagged; out-of-order relayed answers stay picked and keep D9 merge isolated")
PY

echo "pick-any: controller state in Node (no layout)"
if command -v node >/dev/null 2>&1; then
  node - "$U/decision.js" "$B/keel" <<'JS' || fails=$((fails+1))
const assert = require('assert'), fs = require('fs'), vm = require('vm');
const ids = {}, cards = [], notes = [];
function classes() {
  const values = new Set();
  return {contains: x => values.has(x), add: x => values.add(x), remove: x => values.delete(x),
    toggle(x, on) { if (on) values.add(x); else values.delete(x); }};
}
function card(id, pick, rec, tier) {
  const s = {dataset: {id, pick, rec, tier, shape: 'new', cls: ''}, classList: classes()};
  const wrow = {classList: classes()}, w = {value: '', addEventListener() {}, closest: () => wrow};
  const keep = {hidden: true, innerHTML: ''}, confirm = {innerHTML: ''};
  const rows = ['A', 'B', 'C', 'none'].map(l => {
    const text = {textContent: ''}, mark = {title: '', querySelector: () => text};
    return {dataset: l === 'none' ? {none: '1'} : {letter: l}, classList: classes(),
      querySelector: sel => sel === '.box' ? mark : null};
  });
  s.querySelectorAll = sel => sel === 'button.opt.chk' ? rows : sel === 'button.opt[data-letter]' ? rows.slice(0, 3) : [];
  s.querySelector = sel => sel === '.keep' ? keep : sel === '.confirm' ? confirm : sel === 'button.opt[data-none]' ? rows[3] :
    sel.endsWith(' .ot') ? {textContent: 'an option'} : null;
  s._rows = rows; s._keep = keep;
  ids['card-' + id] = s; ids['ans-' + id] = {value: ''}; ids['free-' + id] = w; cards.push(s);
  return s;
}
const a = card('D1', 'any', 'A + C', 'safe'), b = card('D2', 'any', 'none', 'irreversible'), c = card('D3', '', 'B', 'safe');
const context = {window: {}, document: {activeElement: null, getElementById: id => ids[id],
  querySelectorAll: sel => sel === '.dq[data-item]' ? cards : [], addEventListener() {}},
  localStorage: {getItem: () => null}, setTimeout() {}, innerHeight: 900};
vm.createContext(context); vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), context);
const k = context.window.KDC, value = s => ids['ans-' + s.dataset.id].value;
k.init({note: (s, text) => {notes.push([s.dataset.id, text]); return true;}});
for (const pick of ['', 'any']) {
  const s = card(pick === 'any' ? 'D101' : 'D100', pick, 'B', 'safe'), w = ids['free-' + s.dataset.id];
  context.document.activeElement = w;
  for (const phrase of ['Actually defer this', 'A different approach']) {
    for (let i = 1; i <= phrase.length; i++) {
      w.value = phrase.slice(0, i); k.free(s);
    }
    w.value = ''; k.free(s);
    assert.equal(value(s), '', pick + ': clearing stays unanswered');
    assert.equal(s.classList.contains('answered'), false, pick + ': answered class cleared');
    assert.equal(s._keep.hidden, true, pick + ': no note offer without a prior pick');
  }
}
context.document.activeElement = null;
console.log('  ok   incremental typing then clearing without a prior pick stays unanswered, pick-one and pick-any');
assert.equal(k.pick(a, 'C'), 'ticked'); k.pick(a, 'A'); assert.equal(value(a), 'A + C');
k.pick(a, 'A'); assert.equal(value(a), 'C'); k.pick(a, 'C'); assert.equal(value(a), '');
k.pick(a, 'none'); assert.equal(value(a), 'none'); assert(a._rows[3].classList.contains('pick'));
assert.equal(a._rows[3].querySelector('.box').title, 'Ticked'); k.pick(a, 'none'); assert.equal(value(a), '');
assert.equal(k.takeRec(a), 'ticked'); assert.equal(value(a), '= recommended');
k.pick(a, 'B'); assert.equal(value(a), 'A + B + C');
assert.equal(k.chosenSet(a, 'A + A'), null); assert.equal(k.chosenSet(a, 'A + Z'), null);
assert.equal(k.chosenSet(a, 'A AND C').join(' + '), 'A + C'); assert.equal(k.chosenSet(a, 'a, c').join(' + '), 'A + C');
for (const v of ['none of them', 'None of these', 'none.']) assert.equal(k.chosenSet(a, v).length, 0, v);
assert.equal(k.chosenSet(a, 'A + C.').join(' + '), 'A + C'); assert.equal(k.chosenSet(a, '*A* + C').join(' + '), 'A + C');
assert.equal(k.chosenSet(a, '(A + C)').join(' + '), 'A + C');
for (const v of ['(A) + (C)', 'A) + C', '***A*** + C', 'A + ___C', '___A___', 'A + C___', 'a\n.', 'a, c\t.']) assert.equal(k.chosenSet(a, v), null, JSON.stringify(v));   // S2 reads none
assert.equal(k.chosenSet(a, '***A***').join(' + '), 'A'); assert.equal(k.chosenSet(a, 'a, c!').join(' + '), 'A + C');
a.dataset.answer = '(A) + (C)'; a.dataset.set = ''; assert.equal(k.chosenSet(a, '(A) + (C)'), null);   // S2's no-set word stands
// the bare page's reader, as keel's page JS holds it
const bareSet = new Function(fs.readFileSync(process.argv[3], "utf8").match(/function bareSet\(t, all\) \{.*\}/)[0] + '; return bareSet;')();
assert.deepEqual(bareSet('A + C.'), ['A', 'C']); assert.deepEqual(bareSet('*A* + C'), ['A', 'C']); assert.deepEqual(bareSet('(A + C)'), ['A', 'C']);
assert.deepEqual(bareSet('none of these'), []); assert.equal(bareSet('(A) + (C)'), null); assert.equal(bareSet('defer it'), null);
for (const v of ['___A___', 'A + C___', 'a\n.']) assert.equal(bareSet(v), null, JSON.stringify(v));
for (const v of ['I and c', 'a, I and c', "I'd say A", '\uFEFFA + C', 'A\uFEFF+ C', 'none\uFEFF']) assert.equal(bareSet(v), null, JSON.stringify(v));   // S2: none
assert.deepEqual(bareSet('I and C'), ['I', 'C']); assert.deepEqual(bareSet('C and I.'), ['C', 'I']);
for (const v of ['\uFEFFA + C', 'A + C\uFEFF', '\uFEFFnone']) assert.equal(k.chosenSet(a, v), null, JSON.stringify(v));
assert.equal(bareSet('A + D', ['A', 'B', 'C']), null); assert.equal(bareSet('A + A', ['A', 'B', 'C']), null); assert.deepEqual(bareSet('C + A', ['A', 'B', 'C']), ['C', 'A']);
// …and its tap, the page's own fallback KDC (no decision.js): a typed set keeps every letter it names
const bareSrc = fs.readFileSync(process.argv[3], "utf8"), bareAt = bareSrc.indexOf('var KDC = window.KDC || {');
const bareKDC = new Function('$', 'REC_TAKEN', 'bareSet', 'changed', 'window',
  bareSrc.slice(bareAt, bareSrc.indexOf('done(0); } };', bareAt) + 'done(0); } };'.length) + '; return KDC;')(
  id => ids[id], /^=\s*recommended(?:\s*\(accept all\))?$/i, bareSet, () => {}, {confirm: () => true});
const bare = card('D6', 'any', 'A + C', 'safe');
const tap = l => { const r = bare._rows.find(x => (l === 'none' ? x.dataset.none : x.dataset.letter === l)); r.closest = () => bare; bareKDC.click(r); return value(bare); };
for (const [typed, l, want] of [['A + C.', 'B', 'A + B + C'], ['*A* + C', 'B', 'A + B + C'], ['(A + C)', 'B', 'A + B + C'],
    ['none of these', 'none', ''], ['A + C', 'C', 'A'], ['A + D', 'B', 'B'], ['(A) + (C)', 'B', 'B']]) {
  ids['ans-D6'].value = typed; assert.equal(tap(l), want, typed + ' then ' + l);
}
assert.equal(bare._rows[1].classList.contains('pick'), true); assert.equal(bare._rows[1].querySelector('.box').title, 'Ticked');
// the page's note adapter (keel's page JS, given to KDC.init): ✎ Note focuses; Keep's words open a note of their own, never
// lines under a note that holds text (merge drops them once its first line is placed) nor an option-shaped line
const noteAt = bareSrc.indexOf('note: function(s, text){'), noteEnd = bareSrc.indexOf('changed(); return true; } });', noteAt) + 'changed(); return true; }'.length;
const made = [], flashed = [], focused = [], nts = {};
const adapter = new Function('notes', 'noteKey', 'openNote', 'flash', 'changed', 'return ' + bareSrc.slice(noteAt + 'note: '.length, noteEnd))(
  nts, (at, row) => at + '|' + row, (el, text) => { nts['4|'] = {ta: {value: text, focus() { focused.push(1); }}}; made.push(text); },
  (t) => flashed.push(t), () => {});
const here = {getAttribute: n => n === 'data-at' ? '4' : null}, ncard = {dataset: {id: 'D9'}, querySelector: () => here};
assert.equal(adapter(ncard, ''), true); assert.deepEqual(made, ['']);
assert.equal(adapter(ncard, 'my words'), true); assert.equal(nts['4|'].ta.value, 'my words');
assert.equal(adapter(ncard, 'more words'), false); assert.equal(nts['4|'].ta.value, 'my words'); assert(/has a note already/.test(flashed.pop()));
assert.equal(adapter(ncard, ''), true); assert.equal(focused.length, 2);
delete nts['4|']; assert.equal(adapter(ncard, 'Neither, but A:\n- A — too slow\n- B — too costly'), false); assert(/shaped like an option/.test(flashed.pop()));
assert.equal(made.length, 1);
a.dataset.answer = 'A and C, please'; a.dataset.set = 'A + C';
assert.equal(Array.from(k.chosenSet(a, a.dataset.answer)).join(' + '), 'A + C');
assert.equal(k.pick(b, 'A'), 'confirm'); assert.equal(value(b), '');
assert.equal(k.confirm(), 'ticked'); k.pick(b, 'C'); assert.equal(value(b), 'A + C'); assert.equal(k.pending, null);
assert.equal(k.takeRec(b), 'ticked'); k.pick(b, 'none'); assert.equal(value(b), '');
k.pick(c, 'B'); const w = ids['free-D3']; context.document.activeElement = w; w.value = 'A'; k.free(c); w.value = 'A caveat'; k.free(c);
assert.equal(k.kept(c), 'B'); assert.equal(c.dataset.kept, undefined); assert.equal(value(c), 'A caveat'); assert.equal(c._keep.hidden, false);
k.keepNote(c); assert.equal(value(c), 'B'); assert.deepEqual(notes.pop(), ['D3', 'A caveat']);
w.value = 'another caveat'; k.free(c); w.value = ''; k.free(c); assert.equal(value(c), 'B');
k.takeRec(a); const aw = ids['free-D1']; aw.value = 'a set note'; k.free(a); k.keepNote(a);
assert.equal(value(a), '= recommended'); assert.deepEqual(notes.pop(), ['D1', 'a set note']);
w.value = 'must remain'; k.free(c); k.init({note: null}); k.keepNote(c); assert.equal(value(c), 'must remain');
// a words edit that ended on a typed pick forgets the pick it replaced: a later edit cleared restores the pick on screen
const f = card('D7', '', 'B', 'safe'), fw = ids['free-D7']; k.pick(f, 'B');
context.document.activeElement = fw; fw.value = 'A'; k.free(f); assert.equal(value(f), 'A'); assert.equal(k.kept(f), 'B');
context.document.activeElement = null; k.syncAll(); assert.equal(k.kept(f), undefined); assert.equal(fw.value, '');
context.document.activeElement = fw; fw.value = 'x'; k.free(f); assert.equal(k.kept(f), 'A'); fw.value = ''; k.free(f); assert.equal(value(f), 'A');
const g = card('D8', 'any', 'A + C', 'safe'), gw = ids['free-D8']; k.pick(g, 'A');
gw.value = 'A + C'; k.free(g); context.document.activeElement = null; k.syncAll();
context.document.activeElement = gw; gw.value = 'y'; k.free(g); gw.value = ''; k.free(g); assert.equal(value(g), 'A + C');
context.document.activeElement = null;
// a one-way card's confirm says what the press does: Take writes the recommendation, a tick of a ticked row unticks it
const e = card('D5', 'any', 'B', 'irreversible'); ids['ans-D5'].value = 'A + B';
assert.equal(k.takeRec(e), 'confirm'); assert(/You take the recommendation: B\b/.test(e.querySelector('.confirm').innerHTML), e.querySelector('.confirm').innerHTML);
k.cancel(); assert.equal(k.pick(e, 'A'), 'confirm'); assert(/You untick A\b/.test(e.querySelector('.confirm').innerHTML));
k.cancel(); assert.equal(k.pick(e, 'C'), 'confirm'); assert(/You tick C\b/.test(e.querySelector('.confirm').innerHTML)); k.cancel();
// a conditional taken as written keeps its take through the words row: the offer shows, deleted words restore it
const h = card('D9', '', '', 'yours'), hw = ids['free-D9']; h.dataset.cls = 'conditional';
assert.equal(k.takeRec(h), 'picked'); assert.equal(value(h), '= recommended');
context.document.activeElement = hw; hw.value = 'a note'; k.free(h);
assert.equal(h._keep.hidden, false); assert(/Keep the recommendation —/.test(h._keep.innerHTML), h._keep.innerHTML);
hw.value = ''; k.free(h); assert.equal(value(h), '= recommended'); context.document.activeElement = null;
const d = card('D4', 'any', '', 'yours'); d.dataset.cls = 'no set';
assert(k.yoloStopped()); assert.equal(k.takes(a, 'yolo'), false); assert.equal(k.takeRec(d), 'refused');
// a relayed single-pick answer stays answered on its button, keeps the words row clean, and restores intact
const rcard = card('D90', '', 'A', 'irreversible');
rcard.dataset.picked = 'A';
rcard.dataset.answer = 'Relayed from Sam (Sam, chat, 2026-12-05): A';
ids['ans-D90'].value = rcard.dataset.answer;
const rw = ids['free-D90'];
k.sync(rcard);
assert.equal(k.chosen(rcard, ids['ans-D90'].value), 'A');
assert.equal(rcard._rows[0].classList.contains('pick'), true);
assert.equal(rcard._rows[1].classList.contains('pick'), false);
assert.equal(rw.value, '');
assert.equal(rw.closest('.opt').classList.contains('pick'), false);
context.document.activeElement = rw;
rw.value = 'wait to check'; k.free(rcard);
assert.equal(k.kept(rcard), rcard.dataset.answer);
rw.value = ''; k.free(rcard);
assert.equal(ids['ans-D90'].value, rcard.dataset.answer);
context.document.activeElement = null;
// the page hides "Take the recommendation" only where the relayed pick is the recommendation, never for prose naming none
const rule = /relayedRec = (!!\([\s\S]*?\));\n/.exec(fs.readFileSync(process.argv[3], 'utf8'))[1];
const hides = rec => { rcard.dataset.rec = rec;
  return new Function('s', 'v', 'window', 'KDC', 'return ' + rule)(rcard, rcard.dataset.answer, {KDC: k}, k); };
assert.deepEqual(['A', 'B', ''].map(hides), [true, false, false]);
console.log('  ok   real controller: canonical sets, None, spoken state, confirm once, notes preserve words, no-set stop, relayed single-pick');
JS
  # course-priority S1: a click on a one-way conditional's Take it as written, then Return, confirms that card, whatever
  # another card's ring and wherever the click left the browser's focus (Chrome's on the button, Safari's not)
  node - "$U/decision.js" <<'JS' || fails=$((fails+1))
const assert = require('assert'), fs = require('fs'), vm = require('vm');
function run(mode) {
  const classes = () => { const v = new Set(); return {contains: x => v.has(x), add: x => v.add(x), remove: x => v.delete(x),
    toggle(x, on) { if (on === undefined) on = !v.has(x); if (on) v.add(x); else v.delete(x); }}; };
  const ids = {}, cards = [], handlers = {};
  const body = {tagName: 'BODY', sels: [], parent: null, closest: () => null};
  const doc = {activeElement: body, body, getElementById: id => ids[id] || null,
    querySelectorAll: sel => sel === '.dq[data-item]' ? cards : [],
    addEventListener: (t, f) => { (handlers[t] = handlers[t] || []).push(f); }};
  function el(tag, sels, parent) {
    const e = {tagName: tag, sels, parent, classList: classes(), dataset: {}, offsetParent: {},
      getClientRects: () => [1], getBoundingClientRect: () => ({top: 0, bottom: 10, left: 0, width: 10})};
    e.closest = sel => { const ps = sel.split(',').map(x => x.trim()); for (let n = e; n; n = n.parent) if (ps.some(p => n.sels.includes(p))) return n; return null; };
    e.matches = sel => sel.split(',').map(x => x.trim()).some(p => e.sels.includes(p));
    e.focus = () => { doc.activeElement = e; }; e.blur = () => { if (doc.activeElement === e) doc.activeElement = body; };
    e.contains = x => { for (let n = x; n; n = n.parent) if (n === e) return true; return false; };
    return e;
  }
  function card(id, tier, cls, rec, oneway) {
    const s = el('SECTION', ['.dq[data-item]'], null);
    Object.assign(s.dataset, {id, tier, cls, rec, shape: 'new'}); if (oneway) s.dataset.oneway = oneway;
    const opts = ['A', 'B'].map(l => { const b = el('BUTTON', ['button', 'button.opt', 'button.opt[data-letter]', '.dq .opt'], s); b.dataset.letter = l; b.textContent = 'an option'; return b; });
    const confirm = {innerHTML: ''}, take = el('BUTTON', ['button', '[data-act]'], s); take.dataset.act = 'takecond';
    s.querySelectorAll = sel => sel.startsWith('button.opt[data-letter]') ? opts : [];
    s.querySelector = sel => { const m = /data-letter="([A-Z])"/.exec(sel); if (m) return opts.find(o => o.dataset.letter === m[1]) || null;
      return sel === '.confirm' ? confirm : null; };
    s._take = take; s._opts = opts;
    ids['card-' + id] = s; ids['ans-' + id] = {value: ''}; cards.push(s); return s;
  }
  const d2 = card('D2', 'safe', '', 'A'), d4 = card('D4', 'yours', 'conditional', '', 'irreversible');
  const ctx = {window: {}, document: doc, localStorage: {getItem: () => null}, setTimeout: f => f(), innerHeight: 900, scrollBy() {}};
  vm.createContext(ctx); vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), ctx);
  const K = ctx.window.KDC; K.init({});
  const fire = (type, e) => (handlers[type] || []).forEach(f => f(e));
  K.K.focus(d2, 'B', false);                                   // the owner rings D2's B
  fire('pointerdown', {});
  if (mode === 'chrome') doc.activeElement = d4._take;          // a clicked button takes focus
  else if (mode === 'safari-body') doc.activeElement = body;    // the click lets the old focus go
  fire('click', {target: d4._take});
  assert.equal(K.pending && K.pending.id, 'D4', mode + ': the one-way conditional asks first');
  const press = b => { if (b._own) b._own(); fire('click', {target: b}); };   // a button's own listener, then the document's
  function enter(repeat) {
    let prevented = false; const t = doc.activeElement;
    K.K.handle({target: t, key: 'Enter', repeat: !!repeat, preventDefault() { prevented = true; }, composedPath: () => [t]});
    if (!prevented && t !== body && t.sels.includes('button')) press(t);   // the browser presses a focused button
  }
  enter(true);   // Return still held from the press that asked: only a new press confirms
  assert.equal(ids['ans-D4'].value, '', mode + ': a held Return never confirms the conditional'); assert.equal(K.pending && K.pending.id, 'D4');
  enter();
  assert.equal(ids['ans-D4'].value, '= recommended', mode + ': Return confirms the conditional taken as written');
  assert.equal(ids['ans-D2'].value, '', mode + ': the ringed card is left alone');
  // the page's plain Take on a one-way item, another of its options ringed: the same
  const d5 = card('D5', 'irreversible', '', 'A'), plain = el('BUTTON', ['button', '[id^="take-"]'], d5);
  plain._own = () => K.takeRec(d5); K.K.focus(d5, 'B', false);
  if (mode === 'chrome') doc.activeElement = plain; else if (mode === 'safari-body') doc.activeElement = body;
  press(plain); assert.equal(K.pending && K.pending.id, 'D5', mode + ': the plain one-way Take asks first');
  enter(true); assert.equal(ids['ans-D5'].value, '', mode + ': a held Return never confirms the plain Take');
  enter(); assert.equal(ids['ans-D5'].value, '= recommended', mode + ': Return confirms the plain Take');
  // an option of a one-way item, held on its own button, and a letter on a one-way conditional: each asks and waits
  const d6 = card('D6', 'yours', 'conditional', '', 'irreversible'); d6._opts[1].focus();
  enter(); assert.equal(K.pending && K.pending.id, 'D6', mode + ': a letter on a one-way conditional asks first');
  enter(true); assert.equal(ids['ans-D6'].value, '', mode + ': a held Return never confirms the letter');
  enter(); assert.equal(ids['ans-D6'].value, 'B', mode + ': Return again confirms the letter');
  // R held past the auto-repeat takes one card, never the next ones too
  const d7 = card('D7', 'yours', 'conditional', ''), d8 = card('D8', 'yours', 'conditional', ''); doc.activeElement = body; K.K.focus(d7, null, false);
  const r = repeat => K.K.handle({target: body, key: 'r', repeat, preventDefault() {}, composedPath: () => [body]});
  r(false); assert.equal(ids['ans-D7'].value, '= recommended'); K.K.focus(d8, null, false);
  r(true); assert.equal(ids['ans-D8'].value, '', mode + ': a held R never takes the next question');
  r(false); assert.equal(ids['ans-D8'].value, '= recommended', mode + ': a new R does');
}
['chrome', 'safari-keep', 'safari-body'].forEach(run);
console.log('  ok   a click on a one-way conditional\'s Take it as written, then Return, confirms that card, the focus left on the button or not; a held Return never does');
JS
  node - "$T/page.js" <<'JS' || fails=$((fails+1))
const assert = require('assert'), src = require('fs').readFileSync(process.argv[2], 'utf8');
const cut = (a, b) => { const i = src.indexOf(a), j = src.indexOf(b, i); assert(i >= 0 && j > i, a); return src.slice(i, j); };
const body = cut('  var store = null, lastSaved', '  var notes = {}')
  + cut("  // the doc's run priority", '  function answered(){')
  + cut('  function saveDraft(){', '  function stamp(){')
  + cut('  function takeReceipt(r', '  // memo serve')
  + cut('  $("save").addEventListener("click"', '\n  M.items.forEach(');
let clock = 0;
function page(priority, o = {}) {
  const box = v => ({ value: v, on: {}, defaultValue: v, disabled: false, addEventListener(n, f) { this.on[n] = f; } });
  const ids = { 'ans-D1': box(o.answer || ''), 'ans-D2': box(''), feedback: box(''), save: box('') };
  const btns = ['low', 'normal', 'high', 'force'].map(w => Object.assign(box(''), {
    disabled: !!o.disabled, dataset: { prio: w }, classList: { toggle(c, on) { this.on = on; } }
  }));
  const p = { ids, out: [], says: [], draft: o.draft || null, ls: o.ls || { last: '' }, rc: null,
    on: () => btns.filter(b => b.classList.on).map(b => b.dataset.prio).join() };
  const store = { doc: () => ({ set: d => { p.out.push(JSON.parse(JSON.stringify(d)));
    return { then: (ok, no) => p.hold ? p.hold.push(ok, no) : ok({ sent: true }) }; } }) };
  const api = new Function('M', '$', 'document', 'localStorage', 'theStore', 'P',
    `var live=true,notes={},unplaced=[],draftKey='d',main=null,base={tone:'idle'},closed,window={};
     function Date(){this.toISOString=()=>'T'+String(theStore.n=(theStore.n||0)+1+${++clock * 100}).padStart(8,'0');}
     function refresh(){} function changed(){saveDraft();} function receipt(){return P.rc;} function clearNotes(){notes={};}
     function answered(){return 1;} function stamp(){return 'now';} function openNote(){}
     function flash(t){P.says.push(t);} function say(t,w){P.says.push(w+' | '+t);}
     function markSent(a){P.ls.last=a;} function lastSent(){return P.ls.last;} function when(){return '';} function showText(){}
     ${body}; store=theStore; pristine=JSON.stringify(current()); apply(loadDraft());
     return {asText,changed,dirty:()=>prioSet||JSON.stringify(current())!==(lastSaved===null?pristine:lastSaved)};`)(
    { items: [{ id: 'D1', answer: o.answer || '' }, { id: 'D2', answer: '' }], priority, receipt_id: 'r' },
    i => ids[i] || null,
    { querySelectorAll: () => btns, addEventListener: (n, f) => { p.push = r => { p.rc = r; f({ detail: { mode: 'patch', ids: ['r'] } }); }; } },
    { getItem: () => p.draft, setItem: (k, v) => { p.draft = v; }, removeItem: () => { p.draft = null; } }, store, p);
  return Object.assign(p, api, {
    prio: w => btns.find(b => b.dataset.prio === w).on.click(),
    type: (i, v) => { ids[i].value = v; api.changed(); },
    save: () => { ids.save.on.click(); return p.says[p.says.length - 1]; }
  });
}
let p = page('normal'), q;
p.prio('high'); assert(/the priority goes with your next answer/.test(p.save()) && !p.out.length); assert(p.dirty());
p.type('ans-D1', 'A'); assert(/priority high/.test(p.save())); assert.equal(p.out[0].priority, 'high');
p.type('feedback', 'more'); p.save(); assert(!('priority' in p.out[1]));
p.prio('low'); assert(/the priority goes with/.test(p.save()) && p.out.length === 2);
p.type('ans-D1', 'A '); assert(/the priority goes with/.test(p.save()) && p.out.length === 2);
// 10436, 10435, 10530, 11536: receipt moves switch to doc's word, not Unsaved; reopened shows doc's word
p = page('normal'); p.prio('high'); p.type('ans-D1', 'A'); p.save();
p.push({ at: 'x', saves: [p.ls.last], what: 'D1', priority: 'low' });
assert.equal(p.on(), 'low'); assert(!p.dirty()); assert(!/stayed|asked/.test(p.says.pop()));
q = page('low', { ls: p.ls, draft: p.draft }); assert.equal(q.on(), 'low'); assert(!q.dirty());
// 10545: unsent switch is forgotten by reload, nothing stored in draft, never comes back
p = page('normal'); p.prio('high'); p.type('ans-D1', 'A'); p.save(); p.prio('low'); p.type('feedback', 'x');
assert(!/priority|prio/.test(p.draft || ''));
q = page('force', { ls: p.ls, draft: p.draft }); assert.equal(q.on(), 'force');
q.type('ans-D2', 'B'); q.save(); assert(!('priority' in q.out[0]));
q = page('force', { ls: q.ls, draft: q.draft }); assert.equal(q.on(), 'force');
// 10561: an answer the pull kept out goes again with the switch once its receipt clears waiting
p = page('normal'); p.type('ans-D1', 'A'); p.save();
p.push({ at: 'x', saves: [p.ls.last], what: 'D1', kept: ['D1 (a newer comment answers it)'], priority: 'normal' });
p.prio('high'); p.save(); assert.deepEqual([p.out[1].items, p.out[1].priority], [{ D1: 'A' }, 'high']);
// refused Save: switch back to doc's word, sent again only when clicked again
p = page('normal'); p.prio('high'); p.type('ans-D1', 'A'); p.save();
p.push({ at: 'x', saves: [], refused: [{ saved: p.ls.last, why: 'no' }], priority: 'normal' });
assert.equal(p.on(), 'normal'); p.save(); assert(!('priority' in p.out[1]));
// older receipt with no priority leaves the switch; an unsent click survives a receipt
p = page('high'); p.type('ans-D1', 'A'); p.save();
p.push({ at: 'x', saves: [p.ls.last], what: 'D1' }); assert.equal(p.on(), 'high');
p.prio('force'); p.push({ at: 'y', saves: [p.ls.last], what: 'D1', priority: 'low' }); assert.equal(p.on(), 'force');
// click on lit word is a word; disabled button sets nothing; in-flight and failed Saves
p = page('high'); p.prio('high'); p.type('ans-D1', 'A'); p.save(); assert.equal(p.out[0].priority, 'high');
p = page('normal', { disabled: true }); p.prio('high'); assert.equal(p.on(), 'normal'); assert(!p.dirty());
p = page('normal'); p.hold = []; p.prio('high'); p.type('ans-D1', 'A'); p.save(); p.type('feedback', 'x'); p.save();
assert.deepEqual(p.out.map(d => d.priority), ['high', undefined]);
p.hold = []; p.prio('low'); p.type('ans-D2', 'B'); p.save(); p.hold[1]({ code: 'x' }); p.hold = null; p.save();
assert.deepEqual(p.out.slice(2).map(d => d.priority), ['low', 'low']);
// cleared answered decision or internal-whitespace-only edit carries no fresh words for a priority Save
p = page('normal', { answer: 'A B' }); p.type('ans-D1', ''); p.prio('high');
assert(/the priority goes with your next answer/.test(p.save()) && !p.out.length && p.dirty());
p.type('ans-D1', 'A  B'); assert(/the priority goes with your next answer/.test(p.save()) && !p.out.length);
p.type('ans-D2', 'A B'); p.save(); assert.equal(p.out[0].priority, 'high');
p.type('ans-D2', 'A  B'); p.prio('low'); assert(/the priority goes with your next answer/.test(p.save()) && p.out.length === 1);
// earlier receipt while a priority Save is in flight: keeps lit word on success and restores prioSet on failure
p = page('normal'); p.type('ans-D1', 'A'); p.save(); const t1 = p.ls.last;
p.hold = []; p.type('ans-D2', 'B'); p.prio('high'); p.save();
p.push({ at: 'x', saves: [t1], what: 'D1', priority: 'normal' }); assert.equal(p.on(), 'high');
p.hold[1]({ code: 'timeout' }); p.hold = null; p.save(); assert.equal(p.out[2].priority, 'high');
p = page('normal'); p.type('ans-D1', 'A'); p.save(); const t2 = p.ls.last;
p.hold = []; p.type('ans-D2', 'B'); p.prio('high'); p.save();
p.push({ at: 'x', saves: [t2], what: 'D1', priority: 'normal' }); assert.equal(p.on(), 'high');
p.hold[0]({ sent: true }); assert.equal(p.on(), 'high');
// out-of-order rejection of an older Save after a newer Save sent the same word must not re-arm prioSet
p = page('normal'); p.hold = []; p.prio('high'); p.type('ans-D1', 'A'); p.save();
p.prio('high'); p.type('ans-D2', 'B'); p.save();
p.hold[2]({ sent: true }); p.hold[1]({ code: 'timeout' }); p.hold = null;
p.type('feedback', 'note'); p.save(); assert.deepEqual(p.out.map(d => d.priority), ['high', 'high', undefined]);
console.log('  ok   course-priority-steps-s3-redo S4: switch state (10436, 10435, 10530, 10545, 10561, refused, sent once, in flight, failed, older receipt, whitespace/cleared, in-flight receipt)');
JS
  node - "$T/page.js" <<'JS' || fails=$((fails+1))
const assert = require('assert'), src = require('fs').readFileSync(process.argv[2], 'utf8');
const cut = (a, b) => { const i = src.indexOf(a), j = src.indexOf(b, i); assert(i >= 0 && j > i, a); return src.slice(i, j); };
const body = cut('  var sentKey = ', '  // memo serve (the fallback') + cut('  function sentWaiting(){', '  var use = posted');
const T = n => new Date(Date.UTC(2026, 11, 28, 18, n)).toISOString(), DAY = 864e5, NEXT = 'NEXT.';
// a tab: `ls` is the browser's storage, `rc` the receipt its page was drawn with, `drawn` how many days ago
function tab(o = {}) {
  const el = () => ({ on: {}, hidden: false, disabled: false, addEventListener(n, f) { this.on[n] = f; } });
  const ids = { approve: o.none ? null : el(), 'approve-line': el(), noapprove: Object.assign(el(), { hidden: !o.none, textContent: 'No Approve here: WHY' }) };
  const p = { ids, ls: o.ls || {}, rc: o.rc || null, out: [], said: null, clock: Date.now() };
  const store = { doc: () => ({ set: d => { p.out.push(d); return { then: (ok, no) => { p.ok = () => ok({ sent: true }); p.no = () => no({ code: 'x' }); if (!o.hold) p.ok(); } }; } }) };
  Object.assign(p, new Function('M', '$', 'document', 'localStorage', 'P', 'store', 'setInterval',
    `var dirtyNow=false,waiting={},prioSet=false,prioFlight=0,pristine=null,approveDrawn; var base={}; function say(t,w,tone,mark){P.said=[w,t,tone]; base={text:t,word:w,tone:tone,mark:!!mark};} function refresh(){}
     ${body}; P.boot=takeReceipt(receipt())||sentWaiting(); showApprove();
     return {dirty:v=>{dirtyNow=v;approveDrawn();},words:at=>{markSent(at);approveDrawn();},last:lastSent,look:showApprove};`.replace('function receipt(){', 'function receipt(){ return P.rc;'))(
    { items: [], slug: 's', seal: 'SEAL', receipt_id: 'r', approve: { next: o.next === undefined ? NEXT : o.next, holds: o.holds || null, drawn: (Date.now() - (o.drawn || 0) * DAY) / 1000, days: 13 } },
    i => ids[i], { addEventListener: (n, f) => { p.push = r => { p.rc = r; f({ detail: { mode: 'patch', ids: ['r'] } }); }; p.morph = r => { p.rc = r; f({ detail: { mode: 'morph', ids: ['r'] } }); }; }, querySelector: () => null },
    { getItem: k => p.ls[k] || null, setItem: (k, v) => { if (o.bare) throw new Error('no storage'); p.ls[k] = v; } }, p, o.off ? null : store, () => 0));
  p.click = () => ids.approve.on.click.call(ids.approve);
  p.line = () => ids['approve-line'].hidden ? null : ids['approve-line'].textContent;
  p.can = () => !!ids.approve && !ids.approve.hidden && !ids.approve.disabled;
  return p;
}
const taken = (at, what = 'D1') => ({ at: 'x', saves: [at], what, refused: [], kept: [] });
const yes = at => Object.assign(taken(at, 'the approval of 2026-12-28'), { approved: '2026-12-28' });
const no = (at, why) => ({ at: 'x', saves: [], what: 'nothing new', kept: [], refused: [{ saved: at, why, approve: true }] });
const CHANGED = 'Not approved: the doc changed after this page was drawn. Reload, read it, and approve again.';
let p = tab(), q, at;
assert(p.can()); assert.equal(p.line(), 'Approve records your yes in the doc. ' + NEXT);
p.dirty(true); assert(!p.can()); assert(/^Save your words first/.test(p.line())); p.click(); assert.equal(p.out.length, 0);   // unsaved words
p.dirty(false); assert(p.can()); p.click(); at = p.last();
assert.deepEqual(p.out, [{ approve: true, seal: 'SEAL', savedAt: at, items: {}, comments: [], feedback: '' }]);
assert(!p.can()); assert.equal(p.said[0], 'Sent'); assert(/^Approval sent at .*This says Approved once the doc holds it\.$/.test(p.line()));
p.click(); assert.equal(p.out.length, 1);
q = tab({ ls: p.ls }); assert(!q.can()); assert.equal(q.said[0], 'Sent'); assert(/^Approval sent at/.test(q.said[1])); assert(/^Approval sent at/.test(q.line()));   // a reload before the pull
q.push(yes(at)); assert.deepEqual(q.said, ['Approved', 'Approved 2026-12-28, recorded in the doc. ' + NEXT, 'ok']); assert(q.ids.approve.hidden); assert.equal(q.line(), q.said[1]);
q = tab({ ls: p.ls, rc: yes(at), none: true, holds: '2026-12-28' }); assert.equal(q.said[0], 'Approved'); assert.equal(q.line(), q.said[1]);   // the page redrawn with it
q = tab({ rc: yes(at), none: true, holds: '2026-12-28', next: '' }); assert.equal(q.line(), 'Approved 2026-12-28, recorded in the doc.');   // landed, its plan under way: no ship owed
q = tab({ ls: p.ls, rc: yes(at), none: true }); assert.equal(q.line(), null); assert.equal(q.said[0], 'Taken');   // an edit took it out, and opened an item
// one pull, two Approves: the approval stands, whichever click was refused, on an open tab and on the page redrawn
for (const [s, r] of [[T(9), T(8)], [T(8), T(9)]]) {
  const rc = Object.assign(yes(s), { refused: [{ saved: r, why: CHANGED, approve: true }] });
  q = tab({ ls: { 'memo-sent:s': T(9) }, rc, none: true, holds: '2026-12-28' }); assert.equal(q.said[0], 'Approved'); assert(/^Approved/.test(q.line()));
  q = tab({ ls: { 'memo-sent:s': T(9) } }); q.push(rc); assert.equal(q.said[0], 'Approved'); assert(/^Approved/.test(q.line()));
}
q = tab({ ls: p.ls, rc: yes(at) }); assert(q.can()); assert(!/recorded in the doc/.test(q.line()));   // an edit took the approval out since
// refused: the sentence whole; this tab waits for its reload, the redrawn page may approve
p.push(no(at, CHANGED)); assert.deepEqual(p.said, ['Not approved', CHANGED, 'warn']); assert.equal(p.line(), CHANGED); assert(!p.can());
q = tab({ ls: p.ls, rc: no(at, CHANGED) }); assert.equal(q.line(), CHANGED); assert(q.can());
q = tab({ ls: p.ls, rc: no(at, CHANGED), none: true }); assert.equal(q.line(), 'No Approve here: WHY'); assert.equal(q.said[1], CHANGED);   // redrawn without the button
q = tab({ ls: { 'memo-sent:s': T(9) }, rc: Object.assign(no(T(9), CHANGED), { refused: [{ saved: T(8), why: 'bad' }, { saved: T(9), why: CHANGED, approve: true }] }) });
assert.equal(q.said[1], CHANGED + ' 1 older Save was refused.');
// words saved: no Approve until a page is loaded whose receipt covers them
p = tab(); p.words(T(1)); assert(!p.can()); assert(/is on its way/.test(p.line()));
p.push(taken(T(1))); assert.equal(p.said[0], 'Taken'); assert(!p.can()); assert(/^The doc took words in/.test(p.line()));
q = tab({ ls: p.ls }); assert(!q.can()); q = tab({ ls: p.ls, rc: taken(T(1)) }); assert(q.can());
// an Approve refused beside a newer note: the note taken, the refusal named, the refused Approve no "older Save"
q = tab({ ls: { 'memo-sent:s': T(3) }, rc: Object.assign(taken(T(3), '1 note'), { refused: [{ saved: T(2), why: CHANGED, approve: true }] }) });
assert.equal(q.said[0], 'Taken'); assert(q.said[1].endsWith('1 note. ' + CHANGED));
// a words Save refused keeps its own words
q = tab({ ls: { 'memo-sent:s': T(3) }, rc: { at: 'x', saves: [], refused: [{ saved: T(3), why: 'bad' }] } }); assert.equal(q.said[0], 'Refused'); assert(/keeps its words/.test(q.said[1]));
// not sent: the store failed, or is out of reach; a frame with no storage still waits
p = tab({ hold: true }); p.click(); assert(!p.can()); p.no(); assert.equal(p.said[0], 'Failed'); assert(p.can()); assert.equal(p.last(), '');
p = tab({ off: true }); p.click(); assert.equal(p.said[0], 'Not sent'); assert(p.can());
p = tab({ bare: true }); p.click(); assert(!p.can()); assert.equal(p.said[0], 'Sent'); assert(/^Approval sent at/.test(p.line()));
// the days: gone past 13, the sheet's line shown; one day before, there
p = tab({ drawn: 12.9 }); assert(p.can()); assert(p.ids.noapprove.hidden);
p = tab({ drawn: 13.1 }); assert(!p.can()); assert(p.ids.approve.hidden); assert(!p.ids.noapprove.hidden); assert.equal(p.line(), null); p.click(); assert.equal(p.out.length, 0);
console.log('  ok   keel-approve-split S3: the Approve button: unsaved words, the click, a reload before the pull, each receipt, words saved, a failed send, no storage, its days');
JS
  node - "$T/page.js" <<'JS' || fails=$((fails+1))
const assert = require('assert'), src = require('fs').readFileSync(process.argv[2], 'utf8');
const cut = (a, b) => { const i = src.indexOf(a), j = src.indexOf(b, i); assert(i >= 0 && j > i, a); return src.slice(i, j); };
const body = cut('  var sentKey = ', '  // memo serve (the fallback') + cut('  function sentWaiting(){', '  var use = posted');
const T = n => new Date(Date.UTC(2026, 11, 28, 18, n)).toISOString();
Date.now = () => Date.UTC(2026, 11, 28, 19);   // the marks below are an hour old at most: one past a day is dropped
const M = (stamps, state = 'received', at = '2026-12-28T18:05:01.000Z') => ({ received_at: at, received: stamps, state });
const taken = (at, what = 'D1') => ({ at: '2026-12-28T18:06:00Z', saves: [at], what, refused: [], kept: [] });
const partly = (at, what = 'D1') => ({ at: '2026-12-28T18:06:00Z', saves: [at], what, refused: [], kept: ['D2 (git changed it)'] });
const refused = (at, why = 'bad') => ({ at: '2026-12-28T18:06:00Z', saves: [], what: 'nothing new', kept: [], refused: [{ saved: at, why }] });
function tab(o = {}) {
  const el = () => ({ on: {}, hidden: false, disabled: false, addEventListener(n, f) { this.on[n] = f; } });
  const ids = { approve: el(), 'approve-line': el(), noapprove: Object.assign(el(), { hidden: true, textContent: '' }) };
  const p = { ids, ls: o.ls || {}, rc: o.rc || null, said: null, waitingCleared: false, prioChanged: false };
  const store = { doc: () => ({ set: () => ({ then: ok => ok({ sent: true }) }) }) };
  Object.assign(p, new Function('M', '$', 'document', 'localStorage', 'P', 'store', 'setInterval',
    `var dirtyNow=false,waiting={D1:'A'},prioSet=false,prioFlight=0,prio='normal',pristine=null,approveDrawn;
     var base={}; function say(t,w,tone,mark){P.said=[w,t,tone]; base={text:t,word:w,tone:tone,mark:!!mark};} function refresh(){} function showPrio(){P.prioChanged=true;}
     ${body}; P.boot=takeReceipt(receipt())||sentWaiting(); showApprove();
     return {words:at=>{markSent(at);approveDrawn();}, approve:at=>{markSent(at,true);approveDrawn();},
             waiting:()=>waiting, prio:()=>prio, pulled:()=>pulled, look:showApprove};`.replace('function receipt(){', 'function receipt(){ return P.rc;'))(
    { items: [], slug: 'rm', seal: 'SEAL', receipt_id: 'r', approve: { next: 'NEXT.', holds: null, drawn: Date.now() / 1000, days: 13 } },
    i => ids[i], { addEventListener: (n, f) => { p.push = r => { p.rc = r; f({ detail: { mode: 'patch', ids: ['r'] } }); }; p.morph = r => { p.rc = r; f({ detail: { mode: 'morph', ids: ['r'] } }); }; }, querySelector: () => null },
    { getItem: k => p.ls[k] || null, setItem: (k, v) => { p.ls[k] = v; }, removeItem: k => { delete p.ls[k]; } }, p, store, () => 0));
  p.can = () => !ids.approve.hidden && !ids.approve.disabled;
  p.line = () => ids['approve-line'].hidden ? null : ids['approve-line'].textContent;
  return p;
}
// Point 1 & 2: received mark on open tab, wording in page voice, never clears Approve/waiting/pulled, replaced by real receipt
let p = tab(), q;
p.words(T(1));
assert(!p.can());
p.push(M([T(1)], 'received', '2026-12-28T18:01:02.000Z'));
assert.equal(p.said[0], 'Received');
assert.equal(p.said[2], 'sent');
assert(/^Received at .+, taking it into the doc \(your Save of .+\)\.$/.test(p.said[1]), p.said[1]);
assert(!/Taken into the doc|recorded in the doc|Approved/.test(p.said[1]));
assert(!p.pulled(), 'received mark never sets pulled');
assert.deepEqual(p.waiting(), { D1: 'A' }, 'received mark never clears waiting');
assert(!p.can(), 'received mark never clears Approve hold');
assert(/is on its way/.test(p.line()));
// Point 2: real receipts (taken, partly, refused) replace received mark
p.push(taken(T(1)));
assert.equal(p.said[0], 'Taken'); assert.equal(p.said[2], 'ok'); assert(p.pulled()); assert.deepEqual(p.waiting(), {});
assert(!p.ls['memo-recv:rm'], 'real receipt clears stored mark');
// Partly replaces received mark
p = tab(); p.words(T(2)); p.push(M([T(2)], 'received', '2026-12-28T18:02:02.000Z'));
assert.equal(p.said[0], 'Received');
p.push(partly(T(2))); assert.equal(p.said[0], 'Partly'); assert.equal(p.said[2], 'warn');
// Refused replaces received mark
p = tab(); p.words(T(3)); p.push(M([T(3)], 'received', '2026-12-28T18:03:02.000Z'));
assert.equal(p.said[0], 'Received');
p.push(refused(T(3), 'duplicate')); assert.equal(p.said[0], 'Refused'); assert.equal(p.said[2], 'error');
// Point 3: retry mark says Save is safe and will be tried again, never silence, and is replaced by real receipt
p = tab(); p.words(T(4)); p.push(M([T(4)], 'received', '2026-12-28T18:04:01.000Z'));
p.push(M([T(4)], 'retry', '2026-12-28T18:04:05.000Z'));
assert.equal(p.said[0], 'Will retry'); assert.equal(p.said[2], 'warn');
assert(/Your Save is safe and will be tried again\.$/.test(p.said[1]), p.said[1]);
assert(!p.pulled() && !p.can());
// Stale received mark (older, equal, or later clock) never downgrades retry for the same Save
p.push(M([T(4)], 'received', '2026-12-28T18:04:01.000Z'));
assert.equal(p.said[0], 'Will retry');
p.push(M([T(4)], 'received', '2026-12-28T18:04:05.000Z'));
assert.equal(p.said[0], 'Will retry');
p.push(M([T(4)], 'received', '2026-12-28T18:04:09.000Z'));
assert.equal(p.said[0], 'Will retry');
// A newer Save's received mark replaces an older retry mark
p.words(T(5));
p.push(M([T(5)], 'received', '2026-12-28T18:05:01.000Z'));
assert.equal(p.said[0], 'Received');
// Reload while waiting on retry keeps retry wording; real receipt replaces it
p = tab(); p.words(T(4)); p.push(M([T(4)], 'retry', '2026-12-28T18:04:05.000Z'));
q = tab({ ls: p.ls, rc: taken(T(1)) });
assert.equal(q.said[0], 'Will retry'); assert(/safe and will be tried again/.test(q.said[1])); assert(!q.can());
q.push(taken(T(4)));
assert.equal(q.said[0], 'Taken'); assert(!q.ls['memo-recv:rm']);
// Point 4: older mark never overwrites newer real receipt (booted or live-pushed) or newer Save
p = tab({ rc: taken(T(5)) });
assert.equal(p.said[0], 'Taken');
p.push(M([T(5)], 'received', '2026-12-28T18:09:00.000Z'));
assert.equal(p.said[0], 'Taken', 'mark for already-taken Save never overwrites Taken');
p.push(M([T(4)], 'retry', '2026-12-28T18:09:01.000Z'));
assert.equal(p.said[0], 'Taken', 'older retry mark never overwrites newer Taken');
p = tab(); p.words(T(5)); p.push(taken(T(5)));
assert.equal(p.said[0], 'Taken');
p.push(M([T(5)], 'received', '2026-12-28T18:09:00.000Z'));
assert.equal(p.said[0], 'Taken', 'late mark after live-pushed Taken never overwrites it');
p = tab(); p.words(T(6));
p.push(M([T(5)], 'received', '2026-12-28T18:06:01.000Z'));
assert.equal(p.said, null, 'mark for older Save never overwrites newer local Save');
// Redeploy morph with a newer real receipt remembers it and clears covered stored mark without re-saying, blocking older late marks
p = tab({ rc: taken(T(1)) }); p.words(T(2)); p.push(M([T(2)], 'received', '2026-12-28T18:02:01.000Z'));
assert.equal(p.said[0], 'Received');
p.morph(taken(T(5)));
assert.equal(p.said[0], 'Received', 'morph re-says nothing');
assert(!p.ls['memo-recv:rm'], 'morph carrying newer real receipt clears covered stored mark');
p.push(M([T(4)], 'retry', '2026-12-28T18:09:02.000Z'));
assert.equal(p.said[0], 'Received', 'older late mark after morph with newer receipt is ignored');
// Unknown mark state or empty received list is ignored and never treated as a real Taken receipt
p = tab(); p.push({ received_at: '2026-12-28T18:09:03.000Z', received: [T(9)], state: 'unknown' });
assert.equal(p.said, null, 'mark with unknown state is ignored');
assert(!p.pulled(), 'unknown state mark never sets pulled');
p.push({ received_at: '2026-12-28T18:09:04.000Z', received: [], state: 'received' });
assert.equal(p.said, null, 'mark with empty received list is ignored');
assert(!p.pulled(), 'empty received mark never sets pulled');
// Point 4: reload while Save waits still shows received mark (both sender tab and second tab with no lastSent)
p = tab({ rc: taken(T(1)) }); p.words(T(7)); p.push(M([T(7)], 'received', '2026-12-28T18:07:02.000Z'));
q = tab({ ls: p.ls, rc: taken(T(1)) });
assert.equal(q.said[0], 'Received'); assert(/taking it into the doc/.test(q.said[1])); assert(!q.can());
// Second tab (no lastSent) that received the mark also keeps it on reload while Save waits, and holds Approve
const tab2Ls = { 'memo-recv:rm': p.ls['memo-recv:rm'] };
q = tab({ ls: tab2Ls, rc: taken(T(1)) });
assert.equal(q.said[0], 'Received'); assert(!q.can());
// Once redeploy carries the real receipt covering T(7), reload clears stored mark and shows Taken
q = tab({ ls: p.ls, rc: taken(T(7)) });
assert.equal(q.said[0], 'Taken'); assert(!q.ls['memo-recv:rm']); assert(q.can());
// Point 6: watch off/dead sends nothing -> page keeps today's exact wording on reload
p = tab({ ls: { 'memo-sent:rm': T(8) }, rc: taken(T(1)) });
assert.equal(p.said[0], 'Sent'); assert(/is with spacesheep/.test(p.said[1]));
// Early received mark arriving before Approve's set().then() resolves is not overwritten by Sent; pre-existing future lastReal or silent morph never leaves Approve stuck on Sending… (busy)
{
  function approveTab(initRc) {
    let resolveSet, sentAt;
    const el = () => ({ on: {}, hidden: false, disabled: false, addEventListener(n, f) { this.on[n] = f; } });
    const ids = { approve: el(), 'approve-line': el(), noapprove: Object.assign(el(), { hidden: true, textContent: '' }) };
    const r = { ids, ls: {}, rc: initRc || null, said: null };
    const store = { doc: () => ({ set: d => { sentAt = d.savedAt; return { then: ok => { resolveSet = ok; } }; } }) };
    new Function('M', '$', 'document', 'localStorage', 'P', 'store', 'setInterval',
      `var dirtyNow=false,waiting={},prioSet=false,prioFlight=0,prio='normal',pristine=null,approveDrawn;
       var base={}; function say(t,w,tone,mark){P.said=[w,t,tone]; base={text:t,word:w,tone:tone,mark:!!mark};} function refresh(){} function showPrio(){}
       ${body}; P.boot=takeReceipt(receipt())||sentWaiting(); showApprove();`.replace('function receipt(){', 'function receipt(){ return P.rc;'))(
      { items: [], slug: 'rm-race', seal: 'SEAL', receipt_id: 'r', approve: { next: 'NEXT.', holds: null, drawn: Date.now() / 1000, days: 13 } },
      i => ids[i], { addEventListener: (n, f) => {
        r.push = x => { r.rc = x; f({ detail: { mode: 'patch', ids: ['r'] } }); };
        r.morph = x => { r.rc = x; f({ detail: { mode: 'morph', ids: ['r'] } }); };
      }, querySelector: () => null },
      { getItem: k => r.ls[k] || null, setItem: (k, v) => { r.ls[k] = v; }, removeItem: k => { delete r.ls[k]; } }, r, store, () => 0);
    r.click = () => ids.approve.on.click.call(ids.approve);
    r.resolve = res => resolveSet(res);
    r.sentAt = () => sentAt;
    return r;
  }
  let r = approveTab();
  r.click(); r.push(M([r.sentAt()], 'received', r.sentAt()));
  assert.equal(r.said[0], 'Received');
  r.resolve({ sent: true });
  assert.equal(r.said[0], 'Received', 'Approve set().then() never overwrites an already-arrived received mark');
  // Pre-existing future lastReal (clock skew) never leaves Approve stuck on Sending…
  r = approveTab(taken('2099-01-01T00:00:00.000Z'));
  r.click(); assert.equal(r.said[2], 'busy');
  r.resolve({ sent: true });
  assert.equal(r.said[0], 'Sent'); assert.equal(r.said[2], 'sent');
  // In-flight silent morph updating lastReal never leaves Approve stuck on Sending…
  r = approveTab(taken(T(1)));
  r.click(); r.morph(taken('2099-01-01T00:00:00.000Z'));
  assert.equal(r.said[2], 'busy');
  r.resolve({ sent: true });
  assert.equal(r.said[0], 'Sent'); assert.equal(r.said[2], 'sent');
  // In-flight patch delivering real receipt keeps Taken
  r = approveTab();
  r.click(); r.push(taken(r.sentAt()));
  assert.equal(r.said[0], 'Taken');
  r.resolve({ sent: true });
  assert.equal(r.said[0], 'Taken');
  // In-flight older receipt (T1) on Tab 1 + sibling tab writing T2 mark to localStorage -> Tab 1 shows Received for T2
  r = approveTab();
  r.click(); r.push(taken(T(1)));
  assert.equal(r.said[0], 'Taken');
  r.ls['memo-recv:rm-race'] = JSON.stringify(M([r.sentAt()], 'received', r.sentAt()));
  r.resolve({ sent: true });
  assert.equal(r.said[0], 'Received', 'older in-flight receipt must not suppress sibling tab received mark on Approve');
  // Pre-existing future lastReal (clock skew) + older in-flight receipt -> Approve shows Sent, not stale Taken
  r = approveTab(taken('2099-01-01T00:00:00.000Z'));
  r.click(); r.push(taken(T(1)));
  assert.equal(r.said[0], 'Taken');
  r.resolve({ sent: true });
  assert.equal(r.said[0], 'Sent', 'older in-flight receipt under clock skew must not suppress Sent on Approve');
  assert.equal(r.said[2], 'sent');
}
// Save handler: pre-existing future lastReal or silent morph never sticks on Saving… (busy), subsequent edits show Unsaved, and early mark keeps Accept all's tail
{
  const saveBody = cut('  var base = ', '  var store = null,') + '\n'
    + cut('  $("save").addEventListener("click",', '  M.items.forEach(function(it){   // a decision') + '\n' + body;
  function saveTab(initRc) {
    let resolveSet, sentAt;
    const mk = () => ({ on: {}, hidden: false, disabled: false, textContent: '', attrs: {},
      setAttribute(k, v) { this.attrs[k] = v; }, getAttribute(k) { return this.attrs[k] || null; },
      classList: { toggle() {}, remove() {} }, addEventListener(n, f) { this.on[n] = f; } });
    const ids = { save: mk(), status: mk(), state: mk(), 'state-word': mk(), stwrap: mk(),
      approve: mk(), 'approve-line': mk(), noapprove: Object.assign(mk(), { hidden: true }) };
    const s = { ids, ls: {}, rc: initRc || null };
    const store = { doc: () => ({ set: d => { sentAt = d.savedAt; return { then: ok => { resolveSet = ok; } }; } }) };
    Object.assign(s, new Function('M', '$', 'document', 'localStorage', 'P', 'store', 'setInterval', 'clearTimeout', 'setTimeout',
      `var live=true,draftKey='d',waiting={},prioSet=false,prioFlight=0,prio='normal',prioGen=0,pristine=null,lastSaved=null,sent={notes:{},feedback:''},approveDrawn,lastSavedGen=0,lastItems={},saveGen=0;
       var status=$('status'),stateEl=$('state'),wordEl=$('state-word');
       function current(){return {items:{D1:'A'},comments:[],feedback:''};}
       function snapshot(){return {doc:current(),entries:[]};} function stateKey(){return JSON.stringify(current());}
        function answered(){return 1;} function stamp(){return '18:00';}
       function saveDraft(){} function showText(){} function asText(){return '';}
       function refresh(){show();} function showPrio(){}
       ${saveBody}; P.boot=takeReceipt(receipt())||sentWaiting(); showApprove();
       return {click:()=>$('save').on.click.call($('save')), setTail:t=>{tail=t;}, dirty:()=>{dirtyNow=true;show();}};`
        .replace('function receipt(){', 'function receipt(){ return P.rc;'))(
      { items: [{ id: 'D1', answer: '' }], slug: 'rm-save', seal: 'SEAL', receipt_id: 'r', approve: null },
      i => ids[i], { addEventListener: (n, f) => {
        if (n === 'ss:live') {
          s.push = x => { s.rc = x; f({ detail: { mode: 'patch', ids: ['r'] } }); };
          s.morph = x => { s.rc = x; f({ detail: { mode: 'morph', ids: ['r'] } }); };
        }
      }, querySelector: () => null },
      { getItem: k => s.ls[k] || null, setItem: (k, v) => { s.ls[k] = v; }, removeItem: k => { delete s.ls[k]; } }, s, store, () => 0, () => {}, () => 0));
    s.resolve = res => resolveSet(res);
    s.sentAt = () => sentAt;
    s.word = () => ids['state-word'].textContent;
    s.tone = () => ids.state.getAttribute('data-tone');
    s.text = () => ids.status.textContent;
    return s;
  }
  // Pre-existing future lastReal (clock skew) transitions out of busy -> Sent, and later edits show Unsaved
  let s = saveTab(taken('2099-01-01T00:00:00.000Z'));
  s.click(); assert.equal(s.tone(), 'busy');
  s.resolve({ sent: true });
  assert.equal(s.word(), 'Sent'); assert.equal(s.tone(), 'sent');
  s.dirty(); assert.equal(s.word(), 'Unsaved'); assert.equal(s.tone(), 'draft');
  // In-flight silent morph never leaves Save stuck on Saving…
  s = saveTab(taken(T(1)));
  s.click(); s.morph(taken('2099-01-01T00:00:00.000Z'));
  assert.equal(s.tone(), 'busy');
  s.resolve({ sent: true });
  assert.equal(s.word(), 'Sent'); assert.equal(s.tone(), 'sent');
  // Early received mark arriving before Save's set().then() resolves keeps Accept all's tail intact
  s = saveTab();
  s.setTail('Left for you: D2.');
  s.click();
  s.push(M([s.sentAt()], 'received', s.sentAt()));
  assert(s.text().includes('Left for you: D2.'), s.text());
  s.resolve({ sent: true });
  assert.equal(s.word(), 'Received');
  assert(s.text().includes('Left for you: D2.'), 'set().then() must not wipe Accept all tail: ' + s.text());
  // In-flight older receipt (T1) on Tab 1 + sibling tab writing T2 mark to localStorage -> Tab 1 shows Received for T2
  s = saveTab();
  s.click(); s.push(taken(T(1)));
  assert.equal(s.word(), 'Taken');
  s.ls['memo-recv:rm-save'] = JSON.stringify(M([s.sentAt()], 'received', s.sentAt()));
  s.resolve({ sent: true });
  assert.equal(s.word(), 'Received', 'older in-flight receipt must not suppress sibling tab received mark on Save');
  assert.equal(s.tone(), 'sent');
  // Pre-existing future lastReal (clock skew) + older in-flight receipt -> Save shows Sent, not stale Taken
  s = saveTab(taken('2099-01-01T00:00:00.000Z'));
  s.click(); s.push(taken(T(1)));
  assert.equal(s.word(), 'Taken');
  s.resolve({ sent: true });
  assert.equal(s.word(), 'Sent', 'older in-flight receipt under clock skew must not suppress Sent on Save');
  assert.equal(s.tone(), 'sent');
}
// The doc already held the Save's words: no receipt comes, so the watch's cleared mark gives each tab its earlier word back
p = tab({ rc: taken(T(1)) }); p.push(M([T(2)]));
assert.equal(p.said[0], 'Received'); assert(!p.can());
p.push(M([T(1)], 'cleared')); assert.equal(p.said[0], 'Received', 'a cleared mark for an older Save ends no newer one');
p.push(M([T(2)], 'cleared'));
assert.equal(p.said[0], 'Taken'); assert(p.can(), 'Approve comes back'); assert(!p.pulled()); assert(!p.ls['memo-recv:rm']);
q = tab({ ls: p.ls, rc: taken(T(1)) }); assert.equal(q.said[0], 'Taken'); assert(q.can());
p = tab(); p.push(M([T(2)])); p.push(M([T(2)], 'cleared')); assert.equal(p.said[0], 'Not saved');
p = tab(); p.words(T(2)); p.push(M([T(2)])); p.push(M([T(2)], 'cleared'));
assert.equal(p.said[0], 'Sent', 'the sender reads what it read before the mark'); assert(!p.can());
p = tab({ rc: taken(T(3)) }); p.push(M([T(2)], 'cleared')); assert.equal(p.said[0], 'Taken');
// A stored mark past a day hides no receipt and holds no Approve
p = tab({ ls: { 'memo-recv:rm': JSON.stringify(M([T(2)], 'received', '2026-12-27T18:59:00.000Z')) }, rc: taken(T(1)) });
assert.equal(p.said[0], 'Taken'); assert(p.can()); assert(!p.ls['memo-recv:rm']);
p = tab({ ls: { 'memo-recv:rm': JSON.stringify(M([T(2)], 'received', '2026-12-27T19:01:00.000Z')) }, rc: taken(T(1)) });
assert.equal(p.said[0], 'Received'); assert(!p.can());
// Another device's newer Save waits: this browser still reads what its own Save was refused or kept out, and a Taken stays behind the mark
for (const [r, w] of [[refused(T(1)), 'Refused'], [partly(T(1)), 'Partly'], [taken(T(1)), 'Received']]) {
  p = tab(); p.words(T(1)); p.push(M([T(1)])); p.push(M([T(2)])); p.push(r);
  assert.equal(p.said[0], w); assert(!p.can());
  p.push(M([T(2)])); assert.equal(p.said[0], w, 'the same mark pushed again takes no word away');
}
// The same mark pushed again (a page opened elsewhere) never covers a failed Save; unsaved words show over a retry mark
{
  const showBody = cut('  var base = ', '  var store = null,') + body;
  const w = { textContent: '', setAttribute() {}, addEventListener() {}, classList: { remove() {}, toggle() {} } }, ls = {}; let push, rc = null;
  const f = new Function('M', '$', 'document', 'localStorage', 'P', 'store', 'setInterval', 'setTimeout', 'clearTimeout',
    `var status={},wordEl=P.w,stateEl=P.w,waiting={},prioSet=false,prioFlight=0,pristine=null,approveDrawn; function refresh(){show();}
     ${showBody}; return { say, type: v => { dirtyNow = v; show(); } };`.replace('function receipt(){', 'function receipt(){ return P.rc();'))(
    { items: [], slug: 'u', receipt_id: 'r', approve: null }, () => w,
    { addEventListener: (n, g) => { if (n === 'ss:live') push = x => { rc = x; g({ detail: { mode: 'patch', ids: ['r'] } }); }; }, querySelector: () => null },
    { getItem: k => ls[k] || null, setItem: (k, v) => { ls[k] = v; }, removeItem: k => { delete ls[k]; } }, { w, rc: () => rc }, null, () => 0, () => 0, () => 0);
  push(M([T(1)])); f.type(true); assert.equal(w.textContent, 'Unsaved');
  push(M([T(1)], 'retry')); assert.equal(w.textContent, 'Unsaved', 'a retry mark never says safe over unsent words');
  f.type(false); assert.equal(w.textContent, 'Will retry');
  f.say('Not saved (timeout).', 'Failed', 'error');
  push(M([T(1)], 'retry')); assert.equal(w.textContent, 'Failed');
}
// Old page compatibility: mark payload carries no `at`, `saves` or `refused`
const markSample = M([T(1)]);
assert(!('at' in markSample) && !('saves' in markSample) && !('refused' in markSample));
console.log('  ok   save-received-mark: received/retry marks, real receipt replacement, holds preserved, stale mark ignored, reload kept, watch-off unchanged, cleared, dropped after a day, own refusal kept, failed and unsaved words kept');
JS
  node - "$T/page.js" <<'JS' || fails=$((fails+1))
const assert = require('assert'), fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');
const cut = (a, b) => { const i = src.indexOf(a), j = src.indexOf(b, i); assert(i >= 0 && j > i, a); return src.slice(i, j); };
// Real page JS: note editors, generation/tuple snapshot, apply/restore, dirty state, live emit, local POST, offline store (issue [keel-page-sent-key])
const body = cut('  var store = null, lastSaved', '  // ---- decisions:')
  + cut("  // the doc's run priority", '  // ---- the footer')
  + cut('  function saveDraft(){', '  function stamp(){')
  + cut('  $("save").addEventListener("click"', '\n  M.items.forEach(')
  + cut('  // memo serve (the fallback', '  // The spacesheep page:')
  + cut('  var emitted = M.emit ?', '  // a Save this browser');
const ALLOWED_WIRE = new Set(['at', 'row', 'quote', 'text', 'req']);
function checkCleanWire(comments, label) {
  assert(Array.isArray(comments), label + ': comments array');
  comments.forEach((c, idx) => {
    Object.keys(c).forEach(k => assert(ALLOWED_WIRE.has(k), label + '[' + idx + '] leaked key ' + k));
  });
}
function mkEl(tag, attrs = {}) {
  const cls = new Set(), on = {}, kids = [];
  const el = {
    tagName: tag.toUpperCase(), _attrs: Object.assign({}, attrs), children: kids, parentNode: null, nextSibling: null,
    value: '', textContent: '', title: '', rows: 2, type: '', className: '', disabled: false, hidden: false,
    classList: { add: x => cls.add(x), remove: x => cls.delete(x), contains: x => cls.has(x), toggle(x, v) { v ? cls.add(x) : cls.delete(x); } },
    getAttribute(k) { return k in this._attrs ? String(this._attrs[k]) : null; },
    setAttribute(k, v) { this._attrs[k] = String(v); },
    addEventListener(n, f) { (on[n] = on[n] || []).push(f); },
    fire(n, e) { (on[n] || []).forEach(f => f(e || {})); },
    appendChild(ch) { ch.parentNode = el; kids.push(ch); return ch; },
    insertBefore(ch, ref) { ch.parentNode = el; const i = kids.indexOf(ref); if (i >= 0) kids.splice(i, 0, ch); else kids.push(ch); return ch; },
    removeChild(ch) { const i = kids.indexOf(ch); if (i >= 0) kids.splice(i, 1); ch.parentNode = null; },
    closest(sel) {
      if (sel === '.tbl') return this._tbl || null;
      if (sel === 'button.opt' || sel === 'details' || sel === '.dq-h' || sel === '.opts') return null;
      return null;
    },
    focus() { el._focused = (el._focused || 0) + 1; },
    querySelectorAll() { return []; }, querySelector() { return null; }
  };
  return el;
}
function makePage(mode, opts = {}) {
  const main = mkEl('main'), tbl = mkEl('div'); main.appendChild(tbl);
  const anchors = (opts.anchors || [
    { tag: 'tr', at: 10, row: 'A', q: '| A | yes |', tbl: true },
    { tag: 'tr', at: 11, row: 'z', q: '| A | yes |', tbl: true },
    { tag: 'tr', at: 12, row: 'A|B', q: 'q\u0000x', tbl: true },
    { tag: 'li', at: 5, row: '', q: '- yes' },
    { tag: 'li', at: 9, row: '', q: '- yes' },
    { tag: 'div', at: 20, row: '', q: 'R1 text', req: 'R1' },
  ]).map(a => {
    const e = mkEl(a.tag, Object.assign({ 'data-at': a.at, 'data-q': a.q }, a.row ? { 'data-row': a.row } : {}, a.req ? { 'data-req': a.req } : {}));
    if (a.tbl) e._tbl = tbl;
    main.appendChild(e); return e;
  });
  main.querySelectorAll = sel => {
    const m = /^\[data-at="(\d+)"\]$/.exec(sel);
    return m ? anchors.filter(a => a.getAttribute('data-at') === m[1]) : [];
  };
  main.querySelector = sel => {
    const m = /^\[data-req="([^"]+)"\]$/.exec(sel);
    return m ? (anchors.find(a => a.getAttribute('data-req') === m[1]) || null) : null;
  };
  const ids = { 'ans-D1': mkEl('textarea'), 'chip-D1': mkEl('span'), 'reset-D1': mkEl('button'),
    feedback: mkEl('textarea'), save: mkEl('button'), count: mkEl('span'), status: mkEl('span'), state: mkEl('span'), 'state-word': mkEl('span') };
  const p = { anchors, ids, emitted: [], fetched: [], dbWrites: [], dbStored: null, holdDb: null, says: [], draft: opts.draft || null, holdEmit: null, holdPost: null, failEmit: false, postResp: null };
  const M = Object.assign({ slug: 's3', sha: 'sha1', items: [{ id: 'D1', answer: '', shape: 'new' }], priority: 'normal', receipt_id: 'r' },
    mode === 'emit' ? { emit: 'memo-save' } : mode === 'post' ? { post: '/answers' } : {});
  const win = {
    ss: { emit(name, ev) {
      p.emitted.push(JSON.parse(JSON.stringify({ name, ev })));
      if (p.holdEmit) return new Promise((ok, no) => p.holdEmit.push({ ok, no }));
      if (p.failEmit) return Promise.reject({ code: 'emit-fail' });
      return Promise.resolve();
    } },
    claude: mode === 'db' ? { use: () => Promise.resolve({ doc: () => ({
      get: () => Promise.resolve(opts.dbInit ? { exists: true, data: () => JSON.parse(JSON.stringify(opts.dbInit)) } : { exists: false }),
      set: d => {
        const frozen = JSON.parse(JSON.stringify(d));
        p.dbWrites.push(frozen);
        const finish = () => { p.dbStored = frozen; return {}; };
        if (p.holdDb) return new Promise((ok, no) => p.holdDb.push({ ok: () => ok(finish()), no }));
        return Promise.resolve(finish());
      }
    }) }) } : null
  };
  const fetchStub = (url, init) => {
    const bodyObj = JSON.parse(init.body);
    p.fetched.push({ url, body: bodyObj });
    if (p.holdPost) return new Promise((ok, no) => p.holdPost.push({ ok, no }));
    const resp = typeof p.postResp === 'function' ? p.postResp(bodyObj) : (p.postResp || { ok: true, status: 200, json: () => Promise.resolve({ message: 'Saved', closed: false }) });
    return Promise.resolve(resp);
  };
  const doc = {
    createElement: tag => mkEl(tag), querySelectorAll: () => [], addEventListener() {},
    documentElement: { removeAttribute() {}, setAttribute() {} }
  };
  let clk = 0;
  const api = new Function('M', '$', 'document', 'window', 'localStorage', 'fetch', 'main', 'P',
    `var live=!!(M.post||M.emit),draftKey="memo-form:"+M.slug,base={tone:"idle",text:""},dirtyNow=false,closed=false,tail="",clk=0;
     var KDC={syncAll:function(){}},rcShown=0,rcShownAt="";
     function pendingMark(){return null;} function markNewest(){return "";} function showMark(){}
     function Date(){this.toISOString=()=>"2026-12-30T10:00:"+String(++clk).padStart(2,"0")+"Z";this.toTimeString=()=>"10:00";}
     Date.now=function(){return 1798624800000;};
     function show(){} function say(t,w,tone){base={text:t,word:w,tone:tone||"idle"};P.says.push([w,t,tone]);}
     function flash(t,w){P.says.push(["flash:"+w,t]);} function showText(){} function markSent(){} function stamp(){return "10:00";}
     function bridge(){return Promise.resolve();}
     ${body}
     pristine = stateKey();
     apply(loadDraft());
     refresh();
     return {
       openNote, dropNote, notes: () => notes, unplaced: () => unplaced, current, snapshot, stateKey, apply, refresh, saveDraft,
       dirty: () => dirtyNow, saveDisabled: () => $("save").disabled,
       initStore: async () => {
         var use = posted ? Promise.resolve(posted) : emitted ? Promise.resolve(emitted) : window.claude && window.claude.use ? window.claude.use("db") : Promise.resolve(null);
         var db = await use; store = db;
         if (db) { var snap = await db.doc("answers/current").get(); if (snap.exists) { apply(snap.data()); lastSaved = stateKey(); } refresh(); }
       },
       clickSave: () => $("save").fire("click"),
       setNote: (el, val) => {
         openNote(el, "", false);
         const k = elNoteKey(el), n = notes[k];
         n.ta.value = val; n.ta.fire("input");
         return n;
       },
       progSet: (el, val) => { const k = elNoteKey(el); notes[k].set(val); changed(); },
       removeNote: el => { dropNote(elNoteKey(el)); }
     };`)(M, i => ids[i] || null, doc, win,
    { getItem: () => p.draft, setItem: (k, v) => { p.draft = v; }, removeItem: () => { p.draft = null; } }, fetchStub, main, p);
  return Object.assign(p, api);
}
const flush = () => new Promise(r => setImmediate(r));
(async () => {
  // 1. Live emit: two rows with identical quote and text, two like list lines, req + pipe/NUL identity
  let p = makePage('emit'); await p.initStore();
  const [rowA, rowZ, rowPipe, li1, li2, req1] = p.anchors;
  p.setNote(rowA, 'yes');
  assert(p.dirty());
  p.clickSave(); await flush();
  assert.equal(p.emitted.length, 1);
  assert.deepEqual(p.emitted[0].ev.comments, [{ at: 10, row: 'A', quote: '| A | yes |', text: 'yes' }]);
  checkCleanWire(p.emitted[0].ev.comments, 'rowA');
  assert(!p.dirty() && p.saveDisabled() && p.draft === null);
  // Second row with identical quote & text MUST send (old sent.notes[quote+\0+text] dropped it!)
  p.setNote(rowZ, 'yes');
  assert(p.dirty());
  p.clickSave(); await flush();
  assert.equal(p.emitted.length, 2);
  assert.deepEqual(p.emitted[1].ev.comments, [{ at: 11, row: 'z', quote: '| A | yes |', text: 'yes' }]);
  // Two like list lines (same quote "- yes", no row, identical text "yes")
  p.setNote(li1, 'yes'); p.clickSave(); await flush();
  p.setNote(li2, 'yes'); p.clickSave(); await flush();
  assert.deepEqual(p.emitted[2].ev.comments, [{ at: 5, row: '', quote: '- yes', text: 'yes' }]);
  assert.deepEqual(p.emitted[3].ev.comments, [{ at: 9, row: '', quote: '- yes', text: 'yes' }]);
  // Row with "|" and quote with NUL, plus requirement row
  p.setNote(rowPipe, 'yes'); p.setNote(req1, 'yes'); p.clickSave(); await flush();
  assert.equal(p.emitted[4].ev.comments.length, 2);
  checkCleanWire(p.emitted[4].ev.comments, 'pipe+req');
  assert.equal(p.emitted[4].ev.comments[1].req, 'R1');
  // 2. Same editor: fresh edit to "no" and back to "yes" advances generation, marks dirty, and sends again
  p.setNote(rowA, 'no'); p.setNote(rowA, 'yes');
  assert(p.dirty() && !p.saveDisabled());
  p.clickSave(); await flush();
  assert.equal(p.emitted.length, 6);
  assert.deepEqual(p.emitted[5].ev.comments, [{ at: 10, row: 'A', quote: '| A | yes |', text: 'yes' }]);
  // Programmatic replacement (notes[key].set) advances generation and sends again even for same text
  p.progSet(rowA, 'yes');
  assert(p.dirty());
  p.clickSave(); await flush();
  assert.equal(p.emitted.length, 7);
  assert.deepEqual(p.emitted[6].ev.comments, [{ at: 10, row: 'A', quote: '| A | yes |', text: 'yes' }]);
  // 3. Remove and retype "yes" on the same editor sends again
  p.removeNote(rowA); p.setNote(rowA, 'yes');
  assert(p.dirty());
  p.clickSave(); await flush();
  assert.equal(p.emitted.length, 8);
  assert.deepEqual(p.emitted[7].ev.comments, [{ at: 10, row: 'A', quote: '| A | yes |', text: 'yes' }]);
  // Second click with nothing changed sends nothing
  p.clickSave(); await flush();
  assert.equal(p.emitted.length, 8);

  // 4. Failed send leaves notes sendable and keeps draft
  p = makePage('emit'); await p.initStore();
  p.failEmit = true;
  p.setNote(p.anchors[0], 'yes'); p.setNote(p.anchors[1], 'yes');
  p.clickSave(); await flush();
  assert.equal(p.emitted.length, 1);
  assert(!p.saveDisabled() && p.draft !== null && p.dirty());
  p.failEmit = false;
  p.clickSave(); await flush();
  assert.equal(p.emitted.length, 2);
  assert.equal(p.emitted[1].ev.comments.length, 2);
  assert(!p.dirty() && p.draft === null);

  // 5. In-flight edits: frozen subset marked, edit back to "yes" & new note remain sendable + draft kept
  p = makePage('emit'); await p.initStore();
  p.holdEmit = [];
  p.setNote(p.anchors[0], 'yes');
  p.clickSave(); await flush();
  assert.equal(p.emitted.length, 1);
  // While Save 1 is in flight: edit rowA -> "no" -> back to "yes", AND open rowZ -> "ok"
  p.setNote(p.anchors[0], 'no'); p.setNote(p.anchors[0], 'yes'); p.setNote(p.anchors[1], 'ok');
  p.holdEmit.shift().ok(); await flush();
  assert(p.dirty() && p.draft !== null, 'in-flight edit back to yes + new note stay dirty and drafted');
  p.holdEmit = null;
  p.clickSave(); await flush();
  assert.equal(p.emitted.length, 2);
  assert.deepEqual(p.emitted[1].ev.comments.map(c => [c.row, c.text]), [['A', 'yes'], ['z', 'ok']]);
  assert(!p.dirty() && p.draft === null);

  // 6. Out-of-order concurrent Saves: Save 2 resolves before Save 1 -> lastSaved does not regress
  p = makePage('emit'); await p.initStore();
  p.holdEmit = [];
  p.setNote(p.anchors[0], 'first'); p.clickSave(); await flush();
  p.setNote(p.anchors[1], 'second'); p.clickSave(); await flush();
  assert.equal(p.holdEmit.length, 2);
  p.holdEmit[1].ok(); await flush();
  assert(!p.dirty() && p.draft === null);
  p.holdEmit[0].ok(); await flush();
  assert(!p.dirty() && p.draft === null, 'older Save resolving second must not regress dirty state');
  // An answer replaces the one before it: an older Save that ends last leaves the newer answer unsaved, and Save sends it again
  for (const mode of ['emit', 'post']) {
    p = makePage(mode); await p.initStore();
    const held = mode === 'emit' ? p.holdEmit = [] : p.holdPost = [], sent = mode === 'emit' ? p.emitted : p.fetched;
    const item = s => (mode === 'emit' ? s.ev : s.body).items.D1;
    const ok = mode === 'emit' ? undefined : { ok: true, status: 200, json: () => Promise.resolve({ message: 'Saved', closed: false }) };
    p.ids['ans-D1'].value = 'A'; p.refresh(); p.clickSave(); await flush();
    p.ids['ans-D1'].value = 'B'; p.refresh(); p.clickSave(); await flush();
    assert.deepEqual(sent.map(item), ['A', 'B']);
    held[1].ok(ok); await flush();
    assert(!p.dirty() && p.saveDisabled() && p.draft === null, mode + ': the newer answer is saved');
    held[0].ok(ok); await flush();
    assert(p.dirty() && !p.saveDisabled() && p.draft !== null, mode + ': an older answer that ends last leaves the newer one unsaved');
    p.holdEmit = p.holdPost = null;
    p.clickSave(); await flush();
    assert.equal(item(sent[2]), 'B', mode + ': the newer answer goes again');
    assert(!p.dirty() && p.saveDisabled() && p.draft === null);
  }
  // Concurrent Saves where Save 1 succeeds and Save 2 fails: only Save 1's frozen subset is marked sent
  p = makePage('emit'); await p.initStore();
  p.holdEmit = [];
  p.setNote(p.anchors[0], 'only-one'); p.clickSave(); await flush();
  p.setNote(p.anchors[1], 'second-fails'); p.clickSave(); await flush();
  p.holdEmit[0].ok(); p.holdEmit[1].no({ code: 'net' }); await flush();
  assert(p.dirty() && !p.saveDisabled() && p.draft !== null);
  p.holdEmit = null;
  p.clickSave(); await flush();
  assert.deepEqual(p.emitted[2].ev.comments, [{ at: 11, row: 'z', quote: '| A | yes |', text: 'second-fails' }]);
  assert(!p.dirty() && p.draft === null);

  // 7. Draft restore, collisions on restore, and multiple identical unplaced drafts
  const draftDoc = {
    items: { D1: '' }, bases: { D1: '' }, feedback: '',
    comments: [
      { at: 10, row: 'A', quote: '| A | yes |', text: 'first' },
      { at: 10, row: 'A', quote: '| A | yes |', text: 'second' },   // collision on restore!
      { at: 99, row: 'A', quote: 'moved line', text: 'yes' },        // unplaced 1
      { at: 99, row: 'A', quote: 'moved line', text: 'yes' },        // unplaced 2 (identical!)
    ]
  };
  p = makePage('emit', { draft: JSON.stringify(draftDoc) }); await p.initStore();
  assert.equal(Object.keys(p.notes()).length, 1);
  assert.equal(p.unplaced().length, 3, 'colliding note + two identical unplaced drafts preserved');
  assert(p.dirty());
  p.clickSave(); await flush();
  assert.equal(p.emitted.length, 1);
  assert.equal(p.emitted[0].ev.comments.length, 4);
  checkCleanWire(p.emitted[0].ev.comments, 'restored-4');
  // Editing the live editor sends ONLY the live editor, never re-sending the 3 unplaced notes
  p.setNote(p.anchors[0], 'edited');
  p.clickSave(); await flush();
  assert.deepEqual(p.emitted[1].ev.comments, [{ at: 10, row: 'A', quote: '| A | yes |', text: 'edited' }]);
  // Draft stored in localStorage also carries no internal bookkeeping keys
  p.setNote(p.anchors[0], 'unsaved-reload');
  const savedDraft = JSON.parse(p.draft);
  checkCleanWire(savedDraft.comments, 'draft');
  // Reload with unsaved draft restores cleanly and sends again (no durable client ID)
  const p2 = makePage('emit', { draft: p.draft }); await p2.initStore();
  assert(p2.dirty());
  p2.clickSave(); await flush();
  assert.equal(p2.emitted[0].ev.comments.length, 4);

  // 8. Local POST (memo serve --keep): sends only changed notes, handles 409 failure and retry, no bookkeeping on wire
  p = makePage('post'); await p.initStore();
  p.setNote(p.anchors[0], 'yes');
  p.clickSave(); await flush();
  assert.equal(p.fetched.length, 1);
  assert.deepEqual(p.fetched[0].body.comments, [{ at: 10, row: 'A', quote: '| A | yes |', text: 'yes' }]);
  checkCleanWire(p.fetched[0].body.comments, 'post-1');
  p.postResp = { ok: false, status: 409, json: () => Promise.resolve({ message: 'conflict' }) };
  p.setNote(p.anchors[1], 'yes');
  p.clickSave(); await flush();
  assert.equal(p.fetched.length, 2);
  assert.deepEqual(p.fetched[1].body.comments, [{ at: 11, row: 'z', quote: '| A | yes |', text: 'yes' }]);
  assert(!p.saveDisabled() && p.dirty());
  p.postResp = { ok: true, status: 200, json: () => Promise.resolve({ message: 'Saved', closed: false }) };
  p.clickSave(); await flush();
  assert.equal(p.fetched.length, 3);
  assert.deepEqual(p.fetched[2].body.comments, [{ at: 11, row: 'z', quote: '| A | yes |', text: 'yes' }]);
  assert(!p.dirty());
  // Remove + retype on local POST sends again
  p.removeNote(p.anchors[0]); p.setNote(p.anchors[0], 'yes');
  p.clickSave(); await flush();
  assert.equal(p.fetched.length, 4);
  assert.deepEqual(p.fetched[3].body.comments, [{ at: 10, row: 'A', quote: '| A | yes |', text: 'yes' }]);

  // 9. Offline whole-form store (window.claude.use("db"), live === false): loads whole form, saves whole form without filtering
  const initDb = { items: { D1: 'A' }, feedback: 'hi', comments: [
    { at: 10, row: 'A', quote: '| A | yes |', text: 'yes' },
    { at: 11, row: 'z', quote: '| A | yes |', text: 'yes' }
  ] };
  p = makePage('db', { dbInit: initDb }); await p.initStore();
  assert(!p.dirty() && p.saveDisabled(), 'offline store loaded cleanly');
  p.setNote(p.anchors[0], 'no'); p.setNote(p.anchors[0], 'yes');
  assert(p.dirty() && !p.saveDisabled(), 'offline store sees fresh edit back to yes as dirty');
  p.clickSave(); await flush();
  assert.equal(p.dbWrites.length, 1);
  assert.equal(p.dbWrites[0].items.D1, 'A');
  assert.equal(p.dbWrites[0].feedback, 'hi');
  assert.equal(p.dbWrites[0].comments.length, 2, 'offline store writes the whole form, not a delta');
  checkCleanWire(p.dbWrites[0].comments, 'offline-db');

  // Whole-form writes replace storage in completion order, unlike live delta sends.
  p = makePage('db'); await p.initStore();
  p.holdDb = [];
  p.setNote(p.anchors[0], 'old'); p.clickSave(); await flush();
  p.setNote(p.anchors[0], 'new');
  assert(!p.saveDisabled(), 'editing while a database write is pending re-enables Save');
  p.clickSave(); await flush();
  assert.equal(p.holdDb.length, 2);
  p.holdDb[1].ok(); await flush();
  assert.equal(p.dbStored.comments[0].text, 'new');
  assert(!p.dirty() && p.saveDisabled());
  p.holdDb[0].ok(); await flush();
  assert.equal(p.dbStored.comments[0].text, 'old', 'older write completed last and replaced storage');
  assert.equal(p.current().comments[0].text, 'new', 'visible edit survives the older completion');
  assert(p.dirty() && !p.saveDisabled(), 'overwritten newer edit remains dirty and sendable');
  p.holdDb = null;
  p.clickSave(); await flush();
  assert.equal(p.dbStored.comments[0].text, 'new', 'retry repairs the whole-form store');
  assert(!p.dirty() && p.saveDisabled());
  console.log('  ok   keel-save-notes S3 (issue [keel-page-sent-key]): two rows, like list lines, req/pipe, edit back to yes, programmatic set, remove+retype, failed send, in-flight, restore collisions & unplaced, emit, local POST, offline store');
})().catch(e => { console.error(e); process.exit(1); });
JS
else
  echo "  skip the controller state: no node"
fi

# run <name> <probe js>: the page with a probe that writes its log into <pre id="probe">, at 1440 wide (RUN_W), read back.
# The probed copy is run-<name>.html, never <name>.html: `run trade … "$T/trade.html"` once wrote the contrast probe into
# the very page the later runs load, so the note case ran it too and read its leftover "A" (tradeoffs-red, 2026-11-09).
run() {   # run <name> <probe js> [<page>, the suite's page by default]
  python3 - "${3:-$T/page.html}" "$T/run-$1.html" "$2" <<'PY'
import sys
h = open(sys.argv[1]).read()
probe = "<script>addEventListener('load',function(){var log=[],$=function(i){return document.getElementById(i);};" + sys.argv[3] + \
        "});</script>"
open(sys.argv[2], "w").write(h + probe)
PY
  if [ "${RUN_W:-1440}" -lt 500 ]; then
    mv "$T/run-$1.html" "$T/run-$1-inner.html"
    python3 - "$T/run-$1-inner.html" "$T/run-$1.html" "$RUN_W" <<'PY'
import sys
from pathlib import Path
inner, outer, width = sys.argv[1:]
p = Path(inner)
p.write_text(p.read_text() + '''<script>new MutationObserver(function(){var p=document.getElementById('probe');
if(p)parent.postMessage({probe:p.textContent},'*');}).observe(document.body,{childList:true,subtree:true});</script>''')
Path(outer).write_text('''<!doctype html><body style="margin:0"><iframe src="%s" style="width:%spx;height:1800px;border:0"></iframe>
<script>addEventListener('message',function(e){if(!e.data||!e.data.probe)return;var p=document.getElementById('probe')||document.createElement('pre');
p.id='probe';p.textContent=e.data.probe;document.body.appendChild(p);});</script></body>''' % (p.as_uri(), width))
PY
  fi
  local ud="$T/ud-$1" end=$((SECONDS + 90)) cp
  "$CHROME" --headless=new --disable-gpu --no-first-run --use-mock-keychain --user-data-dir="$ud" --virtual-time-budget=6000 \
    --window-size="${RUN_W:-1440}",1800 --dump-dom "file://$T/run-$1.html" 2>/dev/null > "$T/run-$1.dom" & cp=$!
  while [ "$SECONDS" -lt "$end" ]; do grep -q '</html>' "$T/run-$1.dom" 2>/dev/null && break; kill -0 "$cp" 2>/dev/null || break; sleep 0.1; done
  kill "$cp" 2>/dev/null; sleep 0.3; kill -0 "$cp" 2>/dev/null && kill -KILL "$cp" 2>/dev/null; wait "$cp" 2>/dev/null
  sed -n 's/.*<pre id="probe">\([^<]*\)<.*/\1/p' "$T/run-$1.dom"
}
# A Mac's Chrome only, as course.sh's browser cases: a Linux Chrome may exit before a page loads (sandboxes, AppArmor).
if [ "$(uname -s)" != Darwin ] || [ -z "$CHROME" ] || [ ! -x "$CHROME" ]; then
  echo "  skip the keys in Chrome: no headless Chrome on this Mac, or not a Mac"
else
  echo "pick-any: the prototype's 21 clicks, wide and a true phone frame, in all three themes"
  ANY='var errors=[],n=0,extra=0;
    var ok=function(pass,name){n++;if(!pass)errors.push(name);};
    var more=function(pass,name){extra++;if(!pass)errors.push(name);};
    var card=function(i){return $("card-D"+i);},v=function(i){return $("ans-D"+i).value;};
    var button=function(i,l){return card(i).querySelector(l==="none"?"button[data-none]":"button[data-letter="+l+"]");};
    var tap=function(i,l){button(i,l).querySelector(".ot").click();};
    var picked=function(i){return Array.from(card(i).querySelectorAll("button.opt.pick[data-letter]")).map(function(b){return b.dataset.letter;}).join(" + ");};
    // The words row is display:none until its card is the question in focus (decision.css, .opt.free), so a bare
    // w.focus() lands nowhere, each keystroke reads as an ended edit and the typed "A" stays a pick (issue
    // [keel-pickany-ui-red]). Bring the card forward as a click on its words row does (K.focus(s, "free")), then type.
    [1,2].forEach(function(i){
      var w=$("free-D"+i);KDC.K.focus(card(i),"free",false);w.focus();
      if(document.activeElement!==w)errors.push("D"+i+" words row never took focus");
      ["Actually defer this","A different approach"].forEach(function(phrase){
        for(var n=1;n<=phrase.length;n++){w.value=phrase.slice(0,n);w.dispatchEvent(new Event("input",{bubbles:true}));}
        w.value="";w.dispatchEvent(new Event("input",{bubbles:true}));
        more(v(i)===""&&!card(i).classList.contains("answered")&&!card(i).querySelector("button.opt.pick")&&card(i).querySelector(".keep").hidden,"D"+i+" clears text without selecting an intermediate letter");
      });w.blur();
    });
    tap(1,"B");ok(v(1)==="B","D1 B");
    tap(1,"C");ok(v(1)==="C","D1 C replaces B");
    tap(2,"C");tap(2,"A");ok(v(2)==="A + C","listed order");
    tap(2,"B");ok(v(2)==="A + B + C","add B");
    tap(2,"B");ok(v(2)==="A + C","untick B");
    button(2,"A").querySelector(".tro .trv").click();ok(v(2)==="C"&&!card(2).querySelector(".note"),"ticked cells untick, no note");
    button(2,"A").querySelector(".tro .trv").click();ok(v(2)==="A + C"&&!card(2).querySelector(".note"),"cells tick again");
    tap(2,"none");ok(v(2)==="none"&&picked(2)==="","None clears letters");
    tap(2,"D");ok(v(2)==="D"&&!button(2,"none").classList.contains("pick"),"D clears None");
    tap(2,"D");ok(v(2)===""&&!card(2).classList.contains("answered"),"last untick is unanswered");
    $("take-D2").click();ok(v(2)==="= recommended"&&picked(2)==="A + C","Take flags whole set");
    tap(2,"B");ok(v(2)==="A + B + C","tick after Take");
    tap(3,"A");ok(v(3)===""&&card(3).classList.contains("confirming"),"one-way asks before first tick");
    card(3).querySelector("[data-act=confirm]").click();ok(v(3)==="A","one-way confirms");
    tap(3,"C");ok(v(3)==="A + C"&&!card(3).classList.contains("confirming"),"second tick asks no second confirm");
    tap(4,"B");ok(v(4)==="B","pick before words");
    var w=$("free-D4");w.focus();w.value="but keep a failed run for 90";w.dispatchEvent(new Event("input",{bubbles:true}));
    ok(v(4)===w.value&&!card(4).querySelector(".keep").hidden,"words replace pick and offer a note");
    card(4).querySelector("[data-act=keepnote]").click();ok(v(4)==="B"&&card(4).querySelector(".note textarea").value==="but keep a failed run for 90","Keep restores pick, words in note");
    button(1,"C").querySelector(".tro .trv").click();ok(v(1)==="C"&&card(1).querySelectorAll(".note").length===1,"pick-one cells still note");
    ok(card(2).querySelectorAll("button[data-letter]").length===4&&!button(2,"none").hasAttribute("data-letter"),"None is no option letter");
    var prefix="ar"+"ia-";
    ok(!Array.from(document.querySelectorAll("*")).some(function(e){return e.getAttributeNames().some(function(a){return a.indexOf(prefix)===0;});}),"no forbidden attributes");
    more(button(2,"A").querySelector(".box .sr").textContent==="Ticked"&&button(2,"D").querySelector(".box .sr").textContent==="Not ticked","state in words");
    tap(2,"none");tap(2,"none");more(v(2)==="","None unticks itself");
    tap(2,"C");tap(2,"A");w=$("free-D2");w.focus();w.value="explain this set";w.dispatchEvent(new Event("input",{bubbles:true}));
    card(2).querySelector("[data-act=keepnote]").click();more(v(2)==="A + C"&&card(2).querySelector(".note textarea").value==="explain this set","set with a note");
    tap(4,"B");w=$("free-D4");w.focus();w.value="A";w.dispatchEvent(new Event("input",{bubbles:true}));w.value="A caveat";w.dispatchEvent(new Event("input",{bubbles:true}));
    w.value="";w.dispatchEvent(new Event("input",{bubbles:true}));more(v(4)==="B","deleting words restores original pick");w.blur();
    $("take-D3").click();tap(3,"none");more(v(3)===""&&!card(3).classList.contains("confirming"),"Take None then untick, confirmed once");
    KDC.K.focus(card(2),"C",false);button(2,"C").focus();
    var key=function(k){document.activeElement.dispatchEvent(new KeyboardEvent("keydown",{key:k,bubbles:true,cancelable:true}));};
    key("Enter");more(v(2)==="A","Return toggles focused row");
    KDC.K.focus(card(2),"none",false);button(2,"none").focus();key("Enter");more(v(2)==="none","Return picks None");
    $("save").click();setTimeout(function(){
      var draft=JSON.parse(localStorage.getItem("memo-form:"+MEMO.slug));
      more(draft.items.D2==="none"&&draft.items.D4==="B"&&draft.comments.some(function(c){return c.text==="explain this set";}),"Save draft carries set and notes separately");
      more(KDC.K.cur()===card(2),"tick keeps the question focus");
      more(document.documentElement.scrollWidth<=innerWidth+1,"no sideways overflow");
      more(innerWidth===390||innerWidth===1280,"actual viewport width");
      var p=document.createElement("pre");p.id="probe";p.textContent=errors.length?"FAIL "+errors.join("; "):n+" clicks; "+extra+" extra checks passed";document.body.appendChild(p);
    },300);'
  for theme in light dark night; do
    python3 - "$T/any.html" "$T/any-$theme.html" "$theme" <<'PY'
import sys
from pathlib import Path
page = Path(sys.argv[1]).read_text()
theme = "document.documentElement.dataset.theme='%s';" % ("dark" if sys.argv[3] == "night" else sys.argv[3])
if sys.argv[3] == "night": theme += "document.documentElement.dataset.night='';"
Path(sys.argv[2]).write_text(page + "<script>" + theme + "</script>")
PY
    for width in 1280 390; do
      out=$(RUN_W="$width" run "any-$theme-$width" "$ANY" "$T/any-$theme.html")
      check "$out" "21 clicks; 15 extra checks passed" "pick-any at $width px, $theme: sets, None, confirmation, keyboard, note, Save and spoken state"
    done
  done
  out=$(run any-modes 'var s=$("card-D2"),irr=$("card-D3"),folded=function(i){return $("card-D"+i).classList.contains("folded");};
    ["auto","dnd","yolo"].forEach(function(m){KDC.setMode(m);log.push(m+":"+folded(2)+","+folded(3));});KDC.setMode("ask");
    $("acceptall").click();log.push($("ans-D2").value+":"+s.querySelectorAll("button.opt.pick").length);
    $("takeall").querySelector("[data-act=takeirr]").click();log.push($("ans-D3").value+":"+irr.querySelector("button[data-none]").classList.contains("pick"));
    irr.querySelector("button[data-letter=A]").click();log.push($("ans-D3").value+":"+irr.classList.contains("confirming"));
    var p=document.createElement("pre");p.id="probe";p.textContent=log.join(" | ");document.body.appendChild(p);' "$T/any.html")
  check "$out" 'auto:true,false | dnd:true,true | yolo:true,true | = recommended (accept all):2 | = recommended (accept all):true | A:false' "modes and Accept all take recommended sets and none, the one-way bulk confirm only once"
  out=$(run no-set 'KDC.setMode("yolo");var s=$("card-D1"),p=document.createElement("pre");p.id="probe";
    p.textContent=KDC.yoloStopped()+":"+document.querySelectorAll(".dq.folded").length+":"+KDC.takeRec(s);document.body.appendChild(p);' "$T/no-set.html")
  check "$out" 'true:0:refused' "no recommended set: yolo stops the doc and Take refuses"

  echo "code contrast, in Chrome"
  # Each read finishes the page's transitions first: .opt fades its background in (transition: background var(--fast))
  # while its text colour flips at once, so a read in the same tick met a picked row's flag-ink text on the list's
  # surface, not on the flag it settles on (the trade-offs case's 24 low reads, tradeoffs-red, 2026-11-09).
  CODE='var lum=function(c){var a=c.match(/[\d.]+/g).slice(0,3).map(function(x){x=+x/255;return x<=.04045?x/12.92:Math.pow((x+.055)/1.055,2.4);});return .2126*a[0]+.7152*a[1]+.0722*a[2];};
    var pair=function(el){var s=getComputedStyle(el),bg=el;while(getComputedStyle(bg).backgroundColor==="rgba(0, 0, 0, 0)")bg=bg.parentElement;
      var a=lum(s.color),b=lum(getComputedStyle(bg).backgroundColor);return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);};
    var bad=[],n=0,s=$("card-D1"),a=s.querySelector("button.opt[data-letter=A]");
    ["light","dark"].forEach(function(t){document.documentElement.dataset.theme=t;
      [false,true].forEach(function(picked){$("ans-D1").value=picked?"A":"";KDC.sync(s);
        [false,true].forEach(function(focus){if(focus)KDC.K.focus(s,"A",false);else KDC.K.release();document.getAnimations().forEach(function(x){x.finish();});
          s.querySelectorAll("pre,code").forEach(function(el){n++;if(pair(el)<4.5)bad.push(t+":"+picked+":"+focus+":"+el.tagName);});});});});
    var x=document.createElement("pre");x.id="probe";x.textContent=n+" reads; "+(bad.length?bad.join(","):"all at least 4.5:1");document.body.appendChild(x);'
  out=$(run code "$CODE" "$T/code.html")
  check "$out" "32 reads; all at least 4.5:1" "fenced and inline code: both themes, selected and unselected, focused and released"

  echo "the trade-offs rows, in Chrome"
  TRADE=$(printf '%s' "$CODE" | sed 's/s.querySelectorAll("pre,code")/s.querySelectorAll(".trl,.trv")/')
  out=$(run trade "$TRADE" "$T/trade.html")
  check "$out" "144 reads; all at least 4.5:1" "the trade-offs labels and cells: both themes, selected and unselected, focused and released"
  # 500 wide is under the card's 520 px rule, as keel.sh's narrow cases run: the cells counted by where they sit
  PHONE='var s=$("card-D1"),b=s.querySelector("button.opt[data-letter=B]"),t=b.querySelector(".tro"),ot=b.querySelector(".ot").getBoundingClientRect(),r=t.getBoundingClientRect();
    var c=Array.prototype.map.call(t.querySelectorAll(".trc"),function(e){return e.getBoundingClientRect();}),across=c.filter(function(x){return Math.abs(x.top-c[0].top)<2;}).length;
    var fits=r.right<=b.getBoundingClientRect().right+1&&b.scrollWidth<=b.clientWidth+1;
    var x=document.createElement("pre");x.id="probe";x.textContent=across+" across; "+(r.top>=ot.bottom-1?"under its option":"beside: "+r.top+" "+ot.bottom)+"; "+(fits?"fits":"overflows");document.body.appendChild(x);'
  out=$(RUN_W=500 run phone "$PHONE" "$T/trade.html")
  check "$out" "1 across; under its option; fits" "on a phone each row stacks under its option's text, label beside value, inside its button"
  NOTE='var s=$("card-D1"),b=s.querySelector("button.opt[data-letter=B]"),c=s.querySelector("button.opt[data-letter=C]");
    var seen=function(){log.push((s.querySelector(".opts + .note")?"note":"no note")+" "+JSON.stringify($("ans-D1").value));};
    b.querySelector(".tro .trv").click();seen();
    b.querySelector(".tro .trv").click();seen();
    c.querySelector(".tro .trv").click();seen();
    var x=document.createElement("pre");x.id="probe";x.textContent=log.join(" | ");document.body.appendChild(x);'
  out=$(run note "$NOTE" "$T/trade.html")
  check "$out" 'no note "B" | note "B" | note "C"' "a tap on an option's trade-offs cells picks it (the owner, 2026-11-19); a second tap on the picked option's cells notes the row under the options; a tap on another option's cells picks that one"
  out=$(run wide "$PHONE" "$T/trade.html")
  check "$out" "3 across; under its option; fits" "on a wide page the three cells sit side by side under the option"

  echo "the keys, in Chrome"
  out=$(run reelkeys 'var s=$("card-D1"), v=document.createElement("video");v.controls=true;s.querySelector(".dq-ctx").prepend(v);
    $("ans-D1").value="";KDC.sync(s);KDC.K.focus(s,"A",false);v.focus();v.click();
    log.push(document.activeElement===v?"video":"refocused");
    ["ArrowDown","ArrowUp","ArrowLeft","ArrowRight"," ","Enter","r","b"].forEach(function(k){
      var e=new KeyboardEvent("keydown",{key:k,bubbles:true,cancelable:true});v.dispatchEvent(e);
      log.push(e.defaultPrevented?"taken":"native");
    });
    log.push($("ans-D1").value===""?"unpicked":"picked");
    var p=document.createElement("pre");p.id="probe";p.textContent=log.join(" ");document.body.appendChild(p);')
  check "$out" "video native native native native native native native native unpicked" "clicking a reel with an option ringed keeps its focus and native play and seek keys without picking an option"
  KEYS='var key=function(k,o){var e=new KeyboardEvent("keydown",Object.assign({key:k,bubbles:true,cancelable:true},o||{}));(document.activeElement||document.body).dispatchEvent(e);};
    var at=function(){var s=KDC.K.cur();return (s?s.dataset.id:"-")+":"+(KDC.K.kopt==null?"-":KDC.K.kopt);};
    var v=function(i){return JSON.stringify($("ans-"+i).value);};
    var steps=[
      function(){key("ArrowDown");log.push(at());key("ArrowDown");log.push(at());key("ArrowDown");key("ArrowDown");log.push(at());key("ArrowDown");log.push(at());},
      function(){key("ArrowRight");log.push(at());key("ArrowDown");log.push(at());key("ArrowLeft");log.push(at());key("ArrowUp");log.push(at());key("ArrowUp");log.push(at());},
      function(){key("j");log.push(at());key("k");log.push(at());key("Enter");log.push(at());key("Enter");log.push(v("D1"));},
      function(){log.push(at());key("b");log.push(v("D2")+($("card-D2").classList.contains("confirming")?" asks":" picked"));key("Enter");log.push(v("D2"));},
      function(){KDC.K.focus($("card-D3"),null);key("r");log.push(v("D3")+($("card-D3").classList.contains("confirming")?" asks":""));key("Escape");log.push(v("D3")+($("card-D3").classList.contains("confirming")?" asks":" cancelled"));},
      function(){KDC.K.focus($("card-D4"),null);key("r");log.push(v("D4")+" "+($("card-D4").classList.contains("cond-taken")?"as written":"not taken"));KDC.K.focus($("card-D4"),null);key("a");log.push(v("D4")+($("card-D4").classList.contains("cond-taken")?" as written":""));},
      function(){KDC.click($("card-D5").querySelector("button.opt[data-letter=A]"));log.push(v("D5")+" "+JSON.stringify($("free-D5").value)+($("free-D5").closest(".opt").classList.contains("pick")?" words":""));
        var f=$("free-D5");f.focus();f.value="my own words";f.dispatchEvent(new Event("input",{bubbles:true}));log.push(v("D5")+($("card-D5").querySelector("button.opt.pick")?" letter":" no letter"));},
      function(){f=$("free-D5");key("Enter");log.push(document.activeElement===f?"typing":"left the words");KDC.K.focus($("card-D1"),null);key("Escape");log.push(at());
        key("Enter",{metaKey:true});log.push($("status").textContent.indexOf("Kept in this browser only")===0?"saved":"not saved: "+$("status").textContent);},
      function(){["D1","D2"].forEach(function(i){$("ans-"+i).value="";KDC.sync($("card-"+i));});KDC.K.focus($("card-D2"),null);key("a");key("ArrowRight");log.push(($("card-D2").classList.contains("confirming")?"asks":"cancelled")+" "+at());
        key("Enter");log.push(v("D2")+" "+(KDC.pending?KDC.pending.letter:"-"));key("Escape");key("Escape");
        var ce=document.createElement("div");ce.contentEditable="true";document.body.appendChild(ce);KDC.K.focus($("card-D1"),null,false);ce.focus();
        var e=new KeyboardEvent("keydown",{key:"b",bubbles:true,cancelable:true});ce.dispatchEvent(e);log.push(v("D1")+" "+(e.defaultPrevented?"taken":"typed"));ce.blur();
        KDC.K.release();var r=new KeyboardEvent("keydown",{key:"ArrowRight",bubbles:true,cancelable:true});document.body.dispatchEvent(r);
        var dn=new KeyboardEvent("keydown",{key:"ArrowDown",bubbles:true,cancelable:true});KDC.K.focus($("card-D5"),"free",false);document.body.dispatchEvent(dn);
        log.push((r.defaultPrevented?"→ taken":"→ left to the page")+" "+(dn.defaultPrevented?"↓ taken":"↓ left to the page"));}
    ];
    var i=0;(function go(){if(i<steps.length){steps[i++]();setTimeout(go,400);return;}var p=document.createElement("pre");p.id="probe";p.textContent=log.join(" | ");document.body.appendChild(p);})();'
  out=$(run keys "$KEYS")
  IFS='|' read -ra got <<< "$out"; g() { echo "${got[$1]}" | sed 's/^ *//; s/ *$//'; }
  check "$(g 0) $(g 1) $(g 2) $(g 3)" "D1:A D1:B D1:free D2:A" "↓ enters the first row, walks a stacked list row by row to the words, and only then on to the next question's first row"
  check "$(g 4) $(g 5) $(g 6) $(g 7) $(g 8)" "D2:B D2:D D2:C D2:A D1:free" "→ ← across a row of side-by-side buttons; ↓ ↑ to the nearest in the next row; ↑ from the first row back to the question before, its last row"
  check "$(g 9) $(g 10) $(g 11) $(g 12)" 'D2:- D1:- D1:A "A"' "J K question to question, nothing ringed; Return rings the recommended, Return again chooses it"
  check "$(g 13) $(g 14) $(g 15)" 'D2:- "" asks "B"' "after a pick the keys go on to the next owed question; B on a one-way decision asks first, Return confirms it"
  check "$(g 16) $(g 17)" '"" asks "" cancelled' "R on a held pick asks first too; Esc cancels and nothing is written"
  check "$(g 18) $(g 19)" '"= recommended" as written "A"' "R takes a conditional pick as written (course-priority: the build settles the condition); a letter key then picks a letter, the owner's own choice"
  check "$(g 20)" '"A" ""' "a letter picked empties the words (one answer per question)"
  check "$(g 21)" '"my own words" no letter' "words typed unpick the letter at once"
  check "$(g 22) $(g 23)" "left the words -:-" "Return in the words row leaves it, the words kept; Esc lets go of the ring"
  check "$(g 24)" "saved" "⌘↩ saves (a file page has no store: Save's own line, Kept in this browser only)"
  check "$(g 25) $(g 26)" 'cancelled D2:B "" B' "a waiting confirm goes when the ring moves off its option: Return then asks for the ringed one, never confirms the old"
  check "$(g 27)" '"" typed' "a key typed into a contenteditable is typing, never a pick"
  check "$(g 28)" "→ left to the page ↓ left to the page" "with nothing ringed ← → are the page's, and ↓ past the last decision's last row scrolls the page"

  echo "Accept all and the modes, in Chrome"
  GUARD='var v=function(i){return $("ans-"+i).value||"-";};var folded=function(){return KDC.items().filter(function(s){return s.classList.contains("folded");}).map(function(s){return s.dataset.id;}).join(",")||"none";};
    ["auto","dnd","yolo","ask"].forEach(function(m){document.querySelector(".cmode [data-mode="+m+"]").click();log.push(m+"="+folded());});
    $("acceptall").click();log.push(["D1","D2","D3","D4"].map(v).join(","));log.push($("takeall").hidden?"no offer":"offers "+$("takeall").querySelector(".tw b").textContent);
    $("takeall").querySelector("[data-act=takeirr]").click();log.push(v("D2"));log.push($("takeall").hidden?"offer gone":"offer stays");
    $("ans-D2").value="";$("ans-D2").dispatchEvent(new Event("input"));
    KDC.click($("card-D2").querySelector("button.opt[data-letter=B]"));KDC.click($("card-D3").querySelector("button.opt[data-letter=A]"));
    log.push(($("card-D2").classList.contains("confirming")?"D2 asks":"D2 let go")+" "+($("card-D3").classList.contains("confirming")?"D3 asks":"D3 quiet"));
    $("card-D2").querySelector(".confirm [data-act=confirm]").click();log.push(v("D2")+","+v("D3"));
    KDC.K.focus($("card-D1"),"A",false);$("card-D2").querySelector("button.opt[data-letter=C]").focus();var at=function(){var s=KDC.K.cur();return (s?s.dataset.id:"-")+":"+(KDC.K.kopt==null?"-":KDC.K.kopt);};log.push(at());
    document.activeElement.dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowRight",bubbles:true,cancelable:true}));log.push(at());
    var fr=$("card-D2").querySelector(".opt.free");fr.focus();log.push(at()+" "+(document.activeElement===fr?"on the row":"lost"));
    ["D2","D3"].forEach(function(i){$("ans-"+i).value="";$("ans-"+i).dispatchEvent(new Event("input"));});KDC.cancel();
    document.querySelector(".cmode [data-mode=dnd]").click();KDC.K.focus($("card-D2"),null,false);
    var kd=function(k){document.body.dispatchEvent(new KeyboardEvent("keydown",{key:k,bubbles:true,cancelable:true}));};
    kd("b");log.push(v("D2")+" "+($("card-D2").classList.contains("folded")?"folded":"open")+" "+($("card-D2").classList.contains("confirming")?"asks":"quiet"));
    kd("b");log.push(v("D2")+" "+(getComputedStyle($("card-D2").querySelector(".confirm")).display!=="none"?"confirm shown":"confirm hidden"));kd("Enter");log.push(v("D2"));
    var mb=document.querySelector(".cmode [data-mode=ask]");mb.click();mb.focus();kd("j");log.push(document.activeElement===mb?"focus kept on the mode":"focus let go");
    $("acceptall").click();log.push($("status").textContent.indexOf("left for you")>=0?"says what was left":"silent: "+$("status").textContent);
    $("ans-D4").value="A";$("ans-D4").dispatchEvent(new Event("input"));document.querySelector(".cmode [data-mode=yolo]").click();log.push("yolo="+folded());
    $("ans-D4").value="";document.querySelector(".cmode [data-mode=auto]").click();var f1=$("free-D1");$("ans-D1").value="mine";KDC.syncAll();
    KDC.K.focus($("card-D1"),"free",false);f1.focus();f1.value="mine";f1.dispatchEvent(new Event("input",{bubbles:true}));f1.value="";f1.dispatchEvent(new Event("input",{bubbles:true}));
    log.push($("card-D1").classList.contains("folded")?"folded while typing":"fold kept open while typing");
    var p=document.createElement("pre");p.id="probe";p.textContent=log.join(" | ");document.body.appendChild(p);'
  out=$(run guard "$GUARD")
  IFS='|' read -ra got <<< "$out"
  check "$(g 0) $(g 1) $(g 2) $(g 3)" "auto=D1 dnd=D1,D2 yolo=none ask=none" "each mode folds what it takes: auto the safe, dnd the irreversible too; yolo nothing while D4's conditional pick is open, as keel yolo writes nothing"
  check "$(g 18)" "yolo=D3" "…and with D4 answered yolo takes what is open, the held pick too (D1 and D2 are answered by now)"
  check "$(g 19)" "fold kept open while typing" "clearing the words row keeps the card open under the owner's hands"
  check "$(g 4)" "= recommended (accept all),-,-,-" "Accept all takes the safe one-letter pick only: never a one-way, held or conditional one"
  check "$(g 5)" "offers Also the 1 irreversible?" "…then offers the irreversible behind one confirm"
  check "$(g 6) $(g 7)" "= recommended (accept all) offer gone" "…which takes them, marked as Accept all's"
  check "$(g 8)" "D2 let go D3 asks" "one confirm on the page: a second one-way pick lets the first decision's box go"
  check "$(g 9)" "-,-" "…and a confirm button another pick left behind confirms nothing, on either decision"
  check "$(g 10) $(g 11)" "D2:C D2:D" "Tab (the browser's focus) onto an option moves the ring there; the arrows walk on from it"
  check "$(g 12)" "D2:free on the row" "…onto the words row too, the browser's focus kept on it"
  check "$(g 13)" "- open quiet" "a letter on a folded decision only opens it: nothing is asked or picked out of sight"
  check "$(g 14) $(g 15)" "- confirm shown B" "…then the letter asks, its confirm in sight, and Return confirms it"
  check "$(g 16)" "focus let go" "J after a click on a mode lets the button go, so Return reaches the decision, not the mode again"
  check "$(g 17)" "says what was left" "Accept all with nothing safe to take saves nothing and says what it left, and why"

  echo "the bare page and the pre-filled shape, in Chrome"
  out=$(run bare 'var p=function(){var x=document.createElement("pre");x.id="probe";x.textContent=log.join(" | ");document.body.appendChild(x);};
    var err=[];window.addEventListener("error",function(e){err.push(e.message);});
    document.querySelector("#card-D2 button.opt[data-letter=B]").click();log.push($("ans-D2").value);
    $("save").click();setTimeout(function(){log.push($("status").textContent.indexOf("Kept in this browser only")===0?"saved":"not saved");log.push(err.length?"errors: "+err.join("; "):"no errors");p();},300);' "$T/bare.html")
  IFS='|' read -ra got <<< "$out"
  check "$(g 0) $(g 1) $(g 2)" "B saved no errors" "a page without decision.js: a tapped option is its letter, Save saves, and nothing throws"
  out=$(run old 'KDC.K.focus($("card-D1"),null,false);document.body.dispatchEvent(new KeyboardEvent("keydown",{key:"r",bubbles:true,cancelable:true}));
    log.push($("status").textContent.indexOf("pre-filled")>=0?"says pre-filled":"says: "+$("status").textContent);
    var x=document.createElement("pre");x.id="probe";x.textContent=log.join(" | ");document.body.appendChild(x);' "$T/old.html")
  IFS='|' read -ra got <<< "$out"
  check "$(g 0)" "says pre-filled" "R on a pre-filled decision says its answer is the recommendation already"
  out=$(run oldpick 'var err=[];window.addEventListener("error",function(e){err.push(e.message);});
    document.querySelector("#card-D3 button.opt[data-letter=B]").click();
    setTimeout(function(){log.push($("ans-D3").value);log.push($("chip-D3").textContent);
    KDC.K.focus($("card-D3"),null,false);document.body.dispatchEvent(new KeyboardEvent("keydown",{key:"r",bubbles:true,cancelable:true}));
    log.push($("status").textContent.indexOf("no recommended pick")>=0?"R refused":"says: "+$("status").textContent);
    log.push(err.length?"errors: "+err.join("; "):"no errors");
    var x=document.createElement("pre");x.id="probe";x.textContent=log.join(" | ");document.body.appendChild(x);},300);' "$T/old.html")
  IFS='|' read -ra got <<< "$out"
  check "$(g 0) $(g 1) $(g 2) $(g 3)" "B answered R refused no errors" "a Cap park card's B is its letter in the box Save sends; R takes nothing; nothing throws"
  printf '# Conditionals\n\n## Decisions\n\n- **D1 — Rev**\n  - A — fast\n  - B — safe\n\n  Reversible: yes\n\n  ➤ Recommended: A if the probe passes, else B\n\n  ➤ Answer:\n\n- **D2 — One-way**\n  - A — fast\n  - B — safe\n\n  Reversible: no\n\n  ➤ Recommended: A if the probe passes, else B\n\n  ➤ Answer:\n\n- **D3 — Unmarked**\n  - A — fast\n  - B — safe\n\n  ➤ Recommended: A if the probe passes, else B\n\n  ➤ Answer:\n' > "$T/conds.md"
  "$B/keel" build "$T/conds.md" -o "$T/conds.html" > /dev/null
  out=$(run conds 'var c1=$("card-D1"),c2=$("card-D2"),c3=$("card-D3");
    c1.querySelector("[data-act=takecond]").click();
    log.push($("ans-D1").value+":"+(c1.classList.contains("cond-taken")?"taken":"no"));
    c2.querySelector("[data-act=takecond]").click();
    log.push($("ans-D2").value+":"+(c2.classList.contains("confirming")?"asks":"no")+":"+(c2.querySelector(".confirm").textContent.indexOf("Irreversible")>=0?"irr":"other"));
    c2.querySelector(".confirm [data-act=confirm]").click();
    log.push($("ans-D2").value+":"+(c2.classList.contains("cond-taken")?"taken":"no"));
    KDC.K.focus(c3,null,false);document.body.dispatchEvent(new KeyboardEvent("keydown",{key:"r",bubbles:true,cancelable:true}));
    log.push(($("ans-D3").value||"empty")+":"+($("status").textContent.indexOf("Reversible line is missing")>=0?"refused":"other")+":"+(c3.querySelector("[data-act=takecond]")?"btn":"nobtn"));
    var x=document.createElement("pre");x.id="probe";x.textContent=log.join(" | ");document.body.appendChild(x);' "$T/conds.html")
  IFS='|' read -ra got <<< "$out"
  check "$(g 0) $(g 1) $(g 2) $(g 3)" "= recommended:taken :asks:irr = recommended:taken empty:refused:nobtn" "course-priority S1: Take it as written takes reversible conditional at once, confirms one-way first, and unmarked is refused with no button"
  echo "the Approve button, in Chrome (keel-approve-split S3)"
  python3 - "$B/keel" "$T/approve.html" <<'PY'
import sys
from importlib.machinery import SourceFileLoader as L
from pathlib import Path
m = L("m", sys.argv[1]).load_module()
text = "# Widget\n\nStatus: answered — 0 of 0 decisions answered\n\nOne paragraph.\n"
says = {"why": None, "next": "Nothing starts by itself: once the doc is on main, ask a session to run dispatch --ship docs/widget-2026-12-24-with-a-long-name.md."}
page, _ = m.sheep_page(text, "w.md", {"rel": "docs/w.md", "sha": "abcdef0", "branch": "claude/x", "receipt": None, "approve": says})
Path(sys.argv[2]).write_text(page.replace("<head>", "<head><script>window.OUT=[];window.ss={emit:function(n,d){OUT.push([n,d]);}};</script>", 1))
PY
  AP='var b=$("approve"),l=$("approve-line"),can=function(){return b.disabled||b.hidden||getComputedStyle(b).display==="none"?"waits":"ready";};
    setTimeout(function(){
      log.push(can()+" "+(l.textContent.indexOf("Approve records your yes in the doc.")===0));
      var bar=$("savebar").getBoundingClientRect();
      log.push(Array.from($("savebar").querySelectorAll(".btn,.aline")).every(function(x){var r=x.getBoundingClientRect();return !r.width||r.left>=bar.left&&r.right<=bar.right;})?"fits":"overflows");
      var f=$("feedback");f.value="words";f.dispatchEvent(new Event("input"));log.push(can()+" "+(l.textContent.indexOf("Save your words first")===0));
      f.value="";f.dispatchEvent(new Event("input"));log.push(can());
      OUT.length=0;b.click();
      setTimeout(function(){
        var d=(OUT[0]||[0,{}])[1];
        log.push(OUT.length+" "+(OUT[0]||[])[0]+" "+d.approve+" "+(d.seal===MEMO.seal)+" "+d.sha+" "+JSON.stringify([d.items,d.comments,d.feedback]));
        log.push(can()+" "+$("state-word").textContent);
        var x=document.createElement("pre");x.id="probe";x.textContent=log.join(" | ");document.body.appendChild(x);},600);
    },600);'
  for w in 1440 390; do
    out=$(RUN_W=$w run "approve$w" "$AP" "$T/approve.html")
    check "$out" 'ready true | fits | waits true | ready | 1 memo-save true true abcdef0 [{},[],""] | waits Sent' "at $w: ready, waiting on unsaved words, one Save with the seal and no words, then Sent"
  done
  # a reload before the pull: the same browser storage, no receipt yet
  out=$(run approve-again 'setTimeout(function(){log.push($("approve").disabled+" "+$("state-word").textContent+" "+($("approve-line").textContent.indexOf("Approval sent at")===0));
    var x=document.createElement("pre");x.id="probe";x.textContent=log.join(" | ");document.body.appendChild(x);},600);' \
    <(python3 -c 'import sys; h=open(sys.argv[1]).read(); print(h.replace("<head>", "<head><script>localStorage.setItem(\"memo-sent:widget\",\"2099-01-01T00:00:00Z\");localStorage.setItem(\"memo-sent:widget:approve\",\"2099-01-01T00:00:00Z\");</script>", 1))' "$T/approve.html"))
  check "$out" "true Sent true" "a page loaded before the pull took the Approve: Sent, and the button waits"
  echo "note generations, in Chrome (keel-save-notes S3)"
  python3 - "$B/keel" "$T/s3-notes.html" <<'PY'
import sys
from importlib.machinery import SourceFileLoader as L
from pathlib import Path
m = L("m", sys.argv[1]).load_module()
text = "# Notes\n\n| K | V |\n| --- | --- |\n| A | 1 |\n| z | 2 |\n\n- same\n- same\n\n## Open feedback\n"
page, _ = m.sheep_page(text, "n.md", {"rel": "docs/n.md", "sha": "abcdef0", "branch": "claude/x", "receipt": None})
Path(sys.argv[2]).write_text(page.replace("<head>", "<head><script>window.OUT=[];window.ss={emit:function(n,d){if(n===\"memo-save\")OUT.push(JSON.parse(JSON.stringify(d)));}};</script>", 1))
PY
  S3P='var rows=Array.from(document.querySelectorAll("tr[data-row]")),lis=Array.from(document.querySelectorAll("li[data-at]"));
    var type=function(el,v){el.click();var n=el.tagName==="LI"?el.querySelector(".note textarea"):document.querySelector(".tbl + .note textarea");n.value=v;n.dispatchEvent(new Event("input"));return n;};
    setTimeout(function(){
      type(rows[0],"yes");$("save").click();
      setTimeout(function(){
        type(rows[1],"yes");$("save").click();
        setTimeout(function(){
          type(lis[0],"yes");$("save").click();
          setTimeout(function(){
            type(lis[1],"yes");$("save").click();
            setTimeout(function(){
              var t0=document.querySelectorAll(".note textarea")[0];
              t0.value="no";t0.dispatchEvent(new Event("input"));t0.value="yes";t0.dispatchEvent(new Event("input"));
              $("save").click();
              setTimeout(function(){
                var clean=OUT.every(function(d){return d.comments.every(function(c){return !("gen" in c)&&!("key" in c);});});
                log.push(OUT.length+" "+OUT.map(function(d){return d.comments.length;}).join(",")+" "+clean);
                var x=document.createElement("pre");x.id="probe";x.textContent=log.join(" | ");document.body.appendChild(x);},200);
            },200);
          },200);
        },200);
      },200);
    },300);'
  out=$(run s3notes "$S3P" "$T/s3-notes.html")
  check "$out" "5 1,1,1,1,1 true" "Chrome: two rows, two like list lines, and edit back to yes each emit their own clean note"
fi
[ "$fails" -eq 0 ] && { echo "decision: all passed"; exit 0; }
echo "decision: $fails failed"; exit 1
