#!/usr/bin/env bash
# Tests for corpus.py on D10's shape: the Recommended line is the recommendation, the Answer
# block is the owner's (empty = unanswered), and an answer in the doc's own commit is still the owner's (F12).
# A fixture repo under a temporary root stands in for ~/projects. No network, no model.
#                                              bash modules/plumb/bench/decisions/test_corpus.sh
_SL="$(dirname "${BASH_SOURCE[0]}")/../../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
set -u
H="$(cd "$(dirname "$0")" && pwd)"
# left unresolved on purpose: /var is /private/var to git, and corpus.py must cope
T=$(mktemp -d) || exit 1; trap 'rm -rf "$T"' EXIT
fails=0

R="$T/root/overlay"; mkdir -p "$R/docs"
g() { git -C "$R" -c user.name=t -c user.email=t@t "$@"; }
g init -q
D="$R/docs/answers-2026-10-04.md"
cat > "$D" <<'EOF'
# Fixture — design

## Decisions

- **D1 — Pick the format.** Two ways to go.
  A — answer on the arrow line
  B — answer in the block under it
  ➤ Recommended: B
  ➤ Answer:

- **D2 — Ship this week?** Plain yes or no.
  ➤ Recommended: yes, Friday.
  ➤ Answer:

- **D3 — Which store?** Answered in the doc's own commit.
  A — the file
  B — the database
  ➤ Recommended: B
  ➤ Answer:
  A - mine, typed before the first commit
  and kept on two lines

- **D4 — Take the button?**
  ➤ Recommended: keep both
  ➤ Answer:

- **D5 — Left alone.**
  ➤ Recommended: wait
  ➤ Answer:

- **D6 — Old shape still reads.**
  ➤ Answer: yes, pre-filled.

- **D7 — Take the button on a no?**
  ➤ Recommended: no, skip it
  ➤ Answer:
  = recommended

- **D8 — A letter typed lowercase.**
  A — the file
  B — the database
  ➤ Recommended: B — the database
  ➤ Answer:
  b

- **D9 — An ok to a no.**
  ➤ Recommended: not this week
  ➤ Answer:
  ok

- **D10 — Yes, then the other letter.**
  A — the file
  B — the database
  ➤ Recommended: A
  ➤ Answer:
  Yes, B

- **D11 — A word that starts with the letter.**
  A — the file
  B — the database
  ➤ Recommended: B
  ➤ Answer:
  But I would rather keep the file

- **D12 — Agreement in other words.**
  ➤ Recommended: ship Friday
  ➤ Answer:
  lgtm

- **D13 — The letter, a note below it.**
  A — the file
  B — the database
  ➤ Recommended: B (D1). D later
  ➤ Answer:
  B
  with a note on naming

- **D14 — A yes to a no.**
  ➤ Recommended: no, skip it
  ➤ Answer:
  yes

- **D15 — Accepted in bulk.**
  ➤ Recommended: B
  ➤ Answer:

## Open feedback
EOF
cat > "$R/docs/runon-2026-10-04.md" <<'EOF'
# Fixture — a D-list that runs into prose

- **D20 — No heading after the list.**
  ➤ Recommended: B
  ➤ Answer:

That is all for now; the next step is the build.
EOF
g add -A; g commit -qm doc
perl -0pi -e 's/(➤ Recommended: B\n  ➤ Answer:\n)(\n- \*\*D2)/$1  B\n$2/; s/(yes, Friday\.\n  ➤ Answer:\n)/$1  yes, but Monday?\n/; s/(keep both\n  ➤ Answer:\n)/$1  = recommended\n/; s/(Accepted in bulk\.\*\*\n  ➤ Recommended: B\n  ➤ Answer:\n)/$1  = recommended (accept all)\n/' "$D"
g commit -qam answers

CORPUS_ROOT="$T/root" python3 "$H/corpus.py" --bench "$T/bench" > "$T/out" 2>&1
rc=$?; [ "$rc" = 0 ] || tail -5 "$T/out"
check "$rc" "0" "corpus.py runs on the fixture"
py() { python3 -c "import json,sys; d={json.loads(l)['id']: json.loads(l) for l in open('$T/bench/corpus.jsonl')}; $1"; }
check "$(py 'print(sorted(d, key=lambda k: int(k[1:])))')" "['D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7', 'D8', 'D9', 'D10', 'D11', 'D12', 'D13', 'D14', 'D15']" "every item, the new shape included, the run-on one left out"
check "$(grep -c "answer-runs-on': 1" "$T/out")" "1" "D20: prose below an unclosed list is not read as the owner's answer, and the skip is counted"
check "$(py 'print(d["D10"]["kind"], d["D11"]["kind"], d["D12"]["kind"], d["D13"]["kind"], d["D14"]["kind"])')" "overruled overruled accepted-answered accepted+note overruled" "D10–D14: yes-then-B overrules A, a word starting with B is no pick, lgtm agrees, B with a note, a yes to a no"
check "$(py 'print(d["D1"]["y_touched"], d["D5"]["y_touched"], d["D1"]["shape"], "shape" in d["D6"])')" "1 0 new False" "touched = the owner wrote anything; D10 rows carry shape, old rows do not"
check "$(cd "$H" && python3 -c "import json,questions; print(questions.state_for(json.loads(open('$T/bench/corpus.jsonl').readline()))['context']['how_answers_work'][:60])")" "an agent wrote the decision and recorded its recommendation " "questions.py words a D10 row's state as an empty box"
check "$(py 'print(d["D7"]["kind"], d["D8"]["kind"], d["D9"]["kind"])')" "accepted-answered accepted-answered accepted-answered" "D7–D9: the button on a no, a lowercase letter, an ok to a no all agree"
check "$(py 'print(d["D1"]["recommendation"], "|", d["D1"]["final"], "|", d["D1"]["kind"], d["D1"]["known"])')" "B | B | accepted-answered 1" "D1: the recommended letter alone — answered, agreed"
check "$(py 'print(d["D2"]["kind"], d["D2"]["y_touched"], d["D2"]["y_override"])')" "accepted+question 1 0" "D2: a yes with a question"
check "$(py 'print(d["D3"]["recommendation"], "|", d["D3"]["final"].replace(chr(10), "/"))')" "B | A - mine, typed before the first commit/and kept on two lines" "D3: recommendation and answer apart, both lines kept"
check "$(py 'print(d["D3"]["kind"], d["D3"]["y_override"], d["D3"]["wait_hours"])')" "overruled 1 0.0" "D3: an answer in the doc's own commit is the owner's (F12), another letter overrules"
check "$(py 'print(d["D4"]["kind"], d["D4"]["bulk"])')" "accepted-answered 0" "D4: the form's = recommended"
check "$(py 'print(d["D15"]["kind"], d["D15"]["y_override"], d["D15"]["bulk"])')" "accepted-answered 0 1" "D15: Accept all's marker agrees, and reads as bulk (2026-10-04)"
check "$(py 'print(d["D5"]["final"] == "", d["D5"]["kind"], d["D5"]["known"])')" "True accepted-silent 0" "D5: an empty block is unanswered"
check "$(py 'print(d["D6"]["recommendation"], "|", d["D6"]["kind"])')" "yes, pre-filled. | accepted-silent" "D6: the old shape as before"

# rename S2 (M25): a reply marked `**Launched**` settles an item like an old doc's `**Landed**`
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import corpus; print(bool(corpus.DONE_RE.match("  > **Landed** in #5")), bool(corpus.DONE_RE.match("  > **Launched** in #6")))' "$H")" \
  "True True" "DONE_RE: Landed and Launched both mark a reply"

# interruptions-straight: "as recommended" agrees, "superseded, no pick" is neither overruled nor scored,
# and contradictions or option picks in similar words still overrule
S="$T/straight/overlay"; mkdir -p "$S/docs"
gs() { git -C "$S" -c user.name=t -c user.email=t@t "$@"; }
gs init -q
SD="$S/docs/straight-2026-11-30.md"
cat > "$SD" <<'EOF'
# Fixture — straight counts

## Decisions

- **D1 — Plain as recommended.**
  A — first
  B — second
  ➤ Recommended: B
  ➤ Answer:

- **D2 — As recommended with a note.**
  A — first
  B — second
  ➤ Recommended: B
  ➤ Answer:

- **D3 — Yes, as recommended on a negative pick.**
  ➤ Recommended: no, skip it
  ➤ Answer:

- **D4 — Take the recommendation.**
  A — first
  B — second
  ➤ Recommended: A
  ➤ Answer:

- **D5 — Relayed as recommended.**
  A — first
  B — second
  ➤ Recommended: B
  ➤ Answer:

- **D6 — As recommended, then the other option.**
  A — first
  B — second
  ➤ Recommended: A
  ➤ Answer:

- **D7 — As recommended with parenthesised other option.**
  A — first
  B — second
  ➤ Recommended: A
  ➤ Answer:

- **D8 — As recommended, then contradicted.**
  ➤ Recommended: ship Friday
  ➤ Answer:

- **D9 — Negated.**
  A — first
  B — second
  ➤ Recommended: A
  ➤ Answer:

- **D10 — Starts with the word Recommended as a noun.**
  A — first
  B — second
  ➤ Recommended: A
  ➤ Answer:

- **D11 — As recommended with a question mark.**
  A — first
  B — second
  ➤ Recommended: A
  ➤ Answer:

- **D12 — Superseded, no pick.**
  A — first
  B — second
  ➤ Recommended: A
  ➤ Answer:

- **D13 — Superseded by a later design (indefinite article, not option A).**
  A — first
  B — second
  ➤ Recommended: B
  ➤ Answer:

- **D14 — Relayed superseded.**
  A — first
  B — second
  ➤ Recommended: A
  ➤ Answer:

- **D15 — Superseded by a listed option.**
  A — first
  B — second
  ➤ Recommended: A
  ➤ Answer:

- **D16 — Old shape answered as recommended.**
  ➤ Answer: wait

- **D17 — Old shape superseded.**
  ➤ Answer: wait

## Open feedback
EOF
gs add -A; gs commit -qm doc
python3 - "$SD" <<'EOF'
import sys
p = sys.argv[1]
s = open(p).read()
answers = [
    ("Plain as recommended.", "as recommended"),
    ("As recommended with a note.", "As recommended — keep the copy short."),
    ("Yes, as recommended on a negative pick.", "yes, as recommended"),
    ("Take the recommendation.", "Take the recommendation"),
    ("Relayed as recommended.", "Relayed from skipper (skipper, 2026-11-30): as recommended"),
    ("As recommended, then the other option.", "As recommended, B"),
    ("As recommended with parenthesised other option.", "As recommended (option B)"),
    ("As recommended, then contradicted.", "As recommended — no, wait until Monday"),
    ("Negated.", "not as recommended"),
    ("Starts with the word Recommended as a noun.", "Recommended option A is too slow; take B"),
    ("As recommended with a question mark.", "as recommended?"),
    ("Superseded, no pick.", "superseded, no pick"),
    ("Superseded by a later design (indefinite article, not option A).", "Superseded by a later design"),
    ("Relayed superseded.", "Relayed from Sam (Sam, chat, 2026-11-30): Superseded — no pick"),
    ("Superseded by a listed option.", "Superseded by B"),
]
for title, ans in answers:
    old = title + "**"
    idx = s.index(old)
    marker = "  ➤ Answer:\n"
    at = s.index(marker, idx) + len(marker)
    s = s[:at] + "  " + ans + "\n" + s[at:]
s = s.replace("D16 — Old shape answered as recommended.**\n  ➤ Answer: wait",
              "D16 — Old shape answered as recommended.**\n  ➤ Answer: as recommended")
s = s.replace("D17 — Old shape superseded.**\n  ➤ Answer: wait",
              "D17 — Old shape superseded.**\n  ➤ Answer: superseded, no pick (2026-11-26): "
              "the cause was found without either option.")
open(p, "w").write(s)
EOF
gs commit -qam answers
CORPUS_ROOT="$T/straight" python3 "$H/corpus.py" --bench "$T/bench-straight" > "$T/out-straight" 2>&1
rc=$?; [ "$rc" = 0 ] || tail -5 "$T/out-straight"
check "$rc" "0" "corpus.py runs on the straight-counts fixture"
pys() { python3 -c "import json; d={json.loads(l)['id']: json.loads(l) for l in open('$T/bench-straight/corpus.jsonl')}; $1"; }
check "$(pys 'print(d["D1"]["kind"], d["D2"]["kind"], d["D3"]["kind"], d["D4"]["kind"], d["D5"]["kind"])')" \
  "accepted-answered accepted+note accepted-answered accepted-answered accepted-answered" \
  "as recommended (plain, with note, on negative rec, take the recommendation, relayed) all agree"
check "$(pys 'print(sum(d["D%d" % i]["y_override"] for i in range(1, 6)), sum(d["D%d" % i]["known"] for i in range(1, 6)))')" \
  "0 5" "  none of D1–D5 overrules, and all five are known"
check "$(pys 'print(" ".join(d["D%d" % i]["kind"] for i in range(6, 11)))')" \
  "overruled overruled overruled overruled overruled" \
  "refusals: another option, parenthesised option, contradiction, negation and noun-phrase Recommended still overrule"
check "$(pys 'print(d["D11"]["kind"], d["D11"]["y_override"])')" "accepted+question 0" \
  "as recommended? is a question back, not a silent accept or an overrule"
check "$(pys 'print([(d[k]["kind"], d[k]["known"], d[k]["y_touched"], d[k]["y_override"]) for k in ("D12", "D13", "D14")])')" \
  "[('superseded', 0, 0, 0), ('superseded', 0, 0, 0), ('superseded', 0, 0, 0)]" \
  "superseded (no pick, by a later design, relayed): kind superseded, excluded from known/touched/override"
check "$(pys 'print(d["D15"]["kind"], d["D15"]["known"], d["D15"]["y_override"])')" "overruled 1 1" \
  "Superseded by B (a listed option) still overrules"
check "$(pys 'print(d["D16"]["kind"], d["D16"]["known"], d["D16"]["y_override"], d["D16"]["y_touched"], d["D17"]["kind"], d["D17"]["known"], d["D17"]["y_override"])')" \
  "accepted-answered 1 0 1 superseded 0 0" "old-shape items handle as recommended (touched: the owner wrote it) and superseded, no pick too"
# the build review's refusals (2026-12-08): an "as recommended" or "superseded by" that names another option,
# or takes the recommendation back, still overrules; notes and real attested shapes still agree
kinds=$(CORPUS_ROOT="$T/straight" python3 - "$H/corpus.py" <<'PY'
import importlib.util, sys
sp = importlib.util.spec_from_file_location("c", sys.argv[1]); c = importlib.util.module_from_spec(sp); sp.loader.exec_module(c)
O = ["A — keep", "B — drop"]
new = ["As recommended, but B", "As recommended, B is better", "recommended, but B", "as recommended, then switch to B next week",
       "as recommended, but no", "As recommended, but scrap it", "Superseded in favour of B", "Superseded by **B**",
       "superseded by b", "Superseded by D7: B"]
print(" ".join(sorted(set(c.kind_new(False, "A", t, O) for t in new))))
print(c.kind_new(False, "ship Friday", "Recommended: Monday", None), c.kind_new(False, "ship Friday", "recommended", None))
print(c.kind_of(True, False, "B — keep the cache", "as recommended, but C"), c.kind_of(True, False, "B — keep the cache", "Recommended: C"))
print(c.kind_new(False, "A", "As recommended. But note that the new CSS is ugly", O), c.kind_new(False, "A", "Superseded by a later design", O))
L, R = ["A (Recommended)", "B"], {"A (Recommended)"}
print(c.ask_as_recommended("As recommended, but keep it brief", L, R), c.ask_as_recommended("as recommended, B", L, R),
      c.is_superseded("superseded by Wait", ("M", "W"), ["Merge (Recommended)", "Wait"]))
PY
)
check "$kinds" "overruled
overruled accepted-answered
overruled overruled
accepted+note superseded
True False False" "another option or a take-back after as recommended / superseded by still overrules; a plain note and a later design do not"
# S18: corpus.py stores unresolved absolute memo path as repo_path; jev.py passes source + prior for new/old rows, links, .. and veto
check "$(PYTHONPATH="$H:$H/.." python3 - "$T" "$R/docs/answers-2026-10-04.md" "$H/jev.py" <<'PY'
import contextlib, io, json, os, subprocess, sys
T, memo_p, jev_py = sys.argv[1:4]
row = json.loads(open(os.path.join(T, "bench", "corpus.jsonl")).readline())
import questions as q
st = q.state_for(row)
assert row.get("repo_path") == memo_p and st["decision"]["project"] == row["repo"] and memo_p not in json.dumps(st)
import _regatta as _rg
dec_jev = _rg.common().load_source("dec_jev_s18", jev_py)
seen = []
class Stub:
    def check(self, qs, s): return [], []
    def ask(self, s, qs, model=None, source=None, approved=None, caller=None, prior=None):
        seen.append((source, prior, s["decision"]["project"]))
        return {"answers": {"touched": {"noul": 0.1}, "override": {"noul": 0.1}, "attention": {"score": 1}, "missing_info": {"noul": 0.1}}, "cost_usd": 0.0, "ms": 1}
real_load = dec_jev.load_client
dec_jev.load_client = lambda: Stub()
b1 = os.path.join(T, "bench-s18"); os.makedirs(b1, exist_ok=True)
old_f = {k: v for k, v in row.items() if k != "repo_path"}; old_f["key"] += ":old-file"
old_r = dict(old_f, file="", key=row["key"] + ":old-repo")
open(os.path.join(b1, "corpus.jsonl"), "w").write("\n".join(json.dumps(r) for r in (row, old_f, old_r)) + "\n")
sys.argv = ["jev.py", "--bench", b1, "--exclude-repos", ""]
with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()): dec_jev.main()
proj = dec_jev._regatta.abs_path(dec_jev._regatta.projects())
assert seen == [(memo_p, row["repo"], row["repo"]), (os.path.join(proj, old_f["file"]), old_f["repo"], old_f["repo"]), (old_r["repo"], old_r["repo"], old_r["repo"])], seen
cfg, P, E = os.path.join(T, "s18cfg"), os.path.join(T, "s18proj"), os.path.join(T, "s18else")
for d in (os.path.join(cfg, "regatta"), os.path.join(cfg, "wharf"), os.path.join(P, "client"), os.path.join(P, "team"), E): os.makedirs(d, exist_ok=True)
open(os.path.join(cfg, "regatta", "projects"), "w").write(P + "\n")
open(os.path.join(cfg, "regatta", "guarded"), "w").write("vault-guard\n")
open(os.path.join(cfg, "wharf", "repos.json"), "w").write(json.dumps({"repos": {"open": {}, "client/secret": {}, "team/locked": {}}, "scopes": {"priv": {"confidential": True, "repos": ["client/*", "team/locked"]}}}))
os.environ.update(REGATTA_CONFIG=cfg, CLAUDE_REPOS_JSON=os.path.join(cfg, "wharf", "repos.json"), CORPUS_ROOT=P, JEV_LOG=os.path.join(T, "s18-jev.jsonl"), TYPESAFE_API_KEY="sk-test")
import corpus
doc_text = "# D\n\n- **D1 — ship?**\n  ➤ Recommended: B\n  ➤ Answer:\n  B\n"
for repo in (os.path.join(E, "target"), os.path.join(P, "open"), os.path.join(P, "client", "secret")):
    os.makedirs(os.path.join(repo, "docs"), exist_ok=True); open(os.path.join(repo, "docs", "real.md"), "w").write(doc_text)
    subprocess.run(["git", "init", "-q", repo], check=True, timeout=15)
    subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A"], check=True, timeout=15)
    subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], check=True, timeout=15)
os.symlink(os.path.join(E, "target"), os.path.join(P, "client", "secret-link"))
os.symlink("real.md", os.path.join(E, "target", "docs", "link.md"))
os.symlink("docs", os.path.join(E, "target", "notes"))
os.symlink(os.path.join(P, "open", "docs"), os.path.join(P, "client", "secret", "linked-docs"))
os.symlink(os.path.join(P, "open", "docs"), os.path.join(P, "client", "to-open-docs"))
rel_cwd = os.path.join(T, "s18rel"); os.makedirs(rel_cwd, exist_ok=True)
os.symlink(os.path.join(P, "client", "secret"), os.path.join(rel_cwd, "open"))
os.symlink(os.path.join(P, "client", "secret"), os.path.join(P, "~vault"))
os.symlink(os.path.join(P, "client", "secret"), os.path.join(P, "client", "~unlisted"))
sys.modules.pop("common", None)
jev_mod = real_load()
sent = []
jev_mod._request = lambda *a: (sent.append(a[2]), ({"model": "jev-1.14.0", "usage": {"input_tokens": 10}, "answers": {"touched": {"noul": 0.1}, "override": {"noul": 0.1}, "attention": {"score": 1}, "missing_info": {"noul": 0.1}}}, "r1", 1))[1]
dec_jev.load_client = lambda: jev_mod
memo, rows = corpus.load_memo(), []
for idx, fp in enumerate((os.path.join(P, "client", "secret-link", "docs", "link.md"), os.path.join(P, "client", "secret-link", "notes", "real.md"), os.path.join(P, "client", "secret", "linked-docs", "real.md"), os.path.join(P, "client", "to-open-docs", "..", "docs", "real.md"))):
    its, _ = corpus.build(memo, files=[fp])
    assert len(its) == 1 and its[0]["repo_path"] == fp, (fp, its)
    rows.append(dict(its[0], key="lnk-%d" % idx))
cwd0 = os.getcwd()
try:
    os.chdir(rel_cwd)
    its, _ = corpus.build(memo, files=["open/docs/real.md"])
    assert len(its) == 1 and its[0]["repo_path"] == os.path.join(os.getcwd(), "open/docs/real.md"), its
    rows.append(dict(its[0], key="rel"))
    os.chdir(os.path.join(P, "client"))
    its, _ = corpus.build(memo, files=["~unlisted/docs/real.md"])
    assert len(its) == 1 and its[0]["repo_path"] == os.path.join(os.getcwd(), "~unlisted/docs/real.md"), its
    rows.append(dict(its[0], key="tilde-rel"))
finally: os.chdir(cwd0)
assert dec_jev._source({"repo": "~root", "file": "~root/docs/a.md"}) == os.path.join(P, "~root/docs/a.md")
rows.append(dict(rows[0], key="tilde-old", repo="~vault", file="~vault/docs/real.md")); rows[-1].pop("repo_path")
open_its, _ = corpus.build(memo, files=[os.path.join(P, "open", "docs", "real.md")])
assert len(open_its) == 1 and open_its[0]["repo_path"] == os.path.join(P, "open", "docs", "real.md")
veto, ok_row = dict(open_its[0], key="veto-team", repo="team"), dict(open_its[0], key="ok-open")
b2 = os.path.join(T, "s18-bench"); os.makedirs(b2, exist_ok=True)
open(os.path.join(b2, "corpus.jsonl"), "w").write("\n".join(json.dumps(r) for r in rows + [veto, ok_row]) + "\n")
sys.argv = ["jev.py", "--bench", b2, "--exclude-repos", ""]
with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()): dec_jev.main()
preds = {r["key"]: r for r in (json.loads(l) for l in open(os.path.join(b2, "pred-jev.jsonl")))}
for r in rows + [veto]:
    err = preds[r["key"]].get("error", "")
    assert "refused:" in err and P not in err, (r["key"], err)
assert "error" not in preds["ok-open"] and len(sent) == 1 and P not in json.dumps(sent[0])
assert [json.loads(l)["source"] for l in open(os.environ["JEV_LOG"])] == ["open"]
print("ok")
PY
)" "ok" "S18: decisions bench stores memo repo_path, handles old rows, links, .., relative aliases and prior veto"
python3 "$H/../../tests/interruptions_dates.py" "$T" || fails=$((fails+1))
echo
if [ "$fails" = 0 ]; then echo "all green"; else echo "$fails failing"; exit 1; fi
