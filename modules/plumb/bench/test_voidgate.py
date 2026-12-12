#!/usr/bin/env python3
"""voidgate's cases: synthetic runs (a council with no paper, a leaking blinded line, a clean run, a half-void protocol,
a swapped pair, an unreadable record), the writers it guards (VOID.md, score-doc, bench table), and every real run
record this checkout keeps with its expectations: a run folder under docs/plumb/ holding a void-replay.json (a list of
{"name", "expect": [checks], "swap": [[from, to]], "contains": [text], "spend": n, "score_doc": bool}). The records and
their expectations are private; this file names none of them (plumb's AGENTS.md: every fixture synthetic). Exit 0 when
every case passes."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import voidgate as g   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))   # the repo: modules/plumb/bench/../../..
RECORDS = os.path.join(ROOT, "docs", "plumb")
BENCH = os.path.join(HERE, "builders", "bench")
T = tempfile.mkdtemp(prefix="voidgate.")
fails = 0


def check(got, want, name):
    global fails
    if got == want:
        print("  ok   " + name)
    else:
        print("  FAIL %s: expected [%s] got [%s]" % (name, want, got))
        fails += 1


CONTROL = ["## The road", "", "The queue keeps each entry until its run has ended and been read.",
           "A put inherits what the asker set, and the claimed start applies it once.",
           "Nothing here needs a new store: the entry already holds the fields.", "",
           "| step | what | when |", "| --- | --- | --- |", "| S1 | keep the entry past the run's end | first |"]
PRINCIPAL_DOC = ["## Proposed", "", "Answers attach to the entry in any state, and the claimed start applies them.",
                 "Walked over every state the queue can reach: none refused, dropped or lost.",
                 "A host still on today's queue reads the new fields as absent and carries on.", "",
                 "## Steps", "", "- S1 the reducer and its walk, landed alone before any host reads it."]
BLIND_PY = '''import re
MARK = "> *[a line naming how this design was made, removed for blinding]*"
PROCESS = re.compile(r"\\b(council|synthesis|xhigh)\\b", re.I)
DRAFT = re.compile(r"(?<!non-)\\bdraft", re.I)
def normalise(text):
    return text.replace("\u25c6 ", "").replace("\u25c6", "")
'''


# a blind.py whose refusal reads none of the subjects below: the gate's own SELF_REF judged alone, its refusal still there
BLIND_NARROW = BLIND_PY.replace("(council|synthesis|xhigh)", "(xhigh)").replace("(?<!non-)\\bdraft", "\\bdraught\\b")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def blinded(label, case, lines):
    return "# Design %s — %s (blinded)\n\n> *[a line naming how this design was made, removed for blinding]*\n\n%s\n" % (
        label, case, "\n".join(lines))


def run_dir(name, papers=True, leak=None, swap=False, void_rows=0, blind_py=True, ended="success", gate=True):
    """A protocol bench's run: two design cases, control and principal (a council protocol), blinded pairs and a key."""
    d = os.path.join(T, name)
    rows, plan, key = [], [], {"seed": 1, "cases": {}}
    for i, case in enumerate(("road", "lanes")):
        for proto, lines in (("control", CONTROL), ("principal", PRINCIPAL_DOC)):
            raw = os.path.join(d, "designs", "raw", "%s-%s-r1" % (case, proto))
            write(os.path.join(raw, "doc.md.txt"), "# %s\n\nWritten by a head.\n\n%s\n" % (case, "\n".join(lines)))
            row = {"case": case, "kind": "design", "protocol": proto, "rep": 1, "ended": ended if proto == "principal"
                   else "success", "doc_written": True, "cost_list": 2.0 if proto == "control" else 6.0,
                   "council": {"ran": proto == "principal"}, "void": proto == "principal" and i < void_rows}
            if proto == "principal":
                st = {"labels": {"papers": {"A": "codex"} if papers else {}},
                      "receipt": {"states": {"codex": "ok" if papers else "refused", "opus": "refused"}}}
                write(os.path.join(raw, "folder", "council", "state.json.txt"), json.dumps(st))
            rows.append(row)
            plan.append(["cases/%s.json" % case, "design", proto, 1])
        a, b = ("principal", "control") if i == 0 else ("control", "principal")
        if swap and i == 0:
            texts = {"A": CONTROL, "B": PRINCIPAL_DOC}
        else:
            texts = {"A": PRINCIPAL_DOC if a == "principal" else CONTROL, "B": PRINCIPAL_DOC if b == "principal" else CONTROL}
        key["cases"][case] = {"A": {"protocol": a}, "B": {"protocol": b}}
        for lab in "AB":
            lines = list(texts[lab])
            if leak and i == 0 and lab == "A":
                lines.insert(3, leak)
            write(os.path.join(d, "designs", "blind", case, "%s.md" % lab), blinded(lab, case, lines))
    write(os.path.join(d, "results.jsonl"), "".join(json.dumps(r) + "\n" for r in rows))
    write(os.path.join(d, "plan.json"), json.dumps(plan))
    write(os.path.join(d, "key", "blind-key.json"), json.dumps(key))
    if blind_py:
        write(os.path.join(d, "blind.py"), blind_py if isinstance(blind_py, str) else BLIND_PY)
    if gate:   # the bench's own word on which protocol the council sets apart, written with its plan
        write(os.path.join(d, "gate.json"), json.dumps({"council": ["principal"]}))
    return d


def checks(v):
    return sorted({r["check"] for r in v["reasons"]})


def cli(*args):
    p = subprocess.run([sys.executable, *args], capture_output=True, text=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return p.returncode, p.stdout, p.stderr


print("== voidgate: the four checks")
v = g.check(run_dir("clean"))
check((v["void"], v["reasons"]), (False, []), "a clean run (a paper in each synthesis, clean copies, a true key) passes")
check(v["spend"]["list"], 16.0, "a clean run's spend is every row's list cost")

v = g.check(run_dir("nopaper", papers=False))
check(checks(v), ["council", "pairs"], "a council run where no paper reached either synthesis is void, on the council "
      "and on each pair whose council side had none")
check("no arm's paper reached the synthesis (codex refused; opus refused)" in v["reasons"][0]["what"], True,
      "the council reason names each arm's state, from the record")

v = g.check(run_dir("leak", leak="Changed from the draft: the queue keeps the entry until it is read."))
check(checks(v), ["blinding"], "one blinded line naming its draft voids the run, on the blinding")
check("road/A.md still names how it was made in 1 line" in v["reasons"][0]["what"], True,
      "the blinding reason names the copy and counts its lines")
v = g.check(run_dir("leak-process", leak="The synthesis took the second paper's walk as its own evidence here."))
check(checks(v), ["blinding"], "a line blind.py's own PROCESS matches voids the run: its refusal, run again")
v = g.check(run_dir("leak-version", leak="Changed from the first version: the road opens once every host says so.",
                    blind_py=BLIND_NARROW))
check(checks(v), ["blinding"], "a line naming its first version voids the run beside a narrow blind.py (the gate's own tell)")
for n, subject in enumerate(("A non-draft pull request runs the Linux share; a draft PR runs none of it.",
                             "Merging a PR while it is still a draft runs the macOS share alone.",
                             "The sweep's first pass reads the registry before any host claims.",
                             "A host still on the previous version of dispatch reads the new fields as absent.",
                             "The owner drafts the brief, and the queue keeps it with the entry.")):
    v = g.check(run_dir("not-leak-%d" % n, leak=subject, blind_py=BLIND_NARROW))
    check(v["void"], False, "a design's own subject is not the gate's own tell: %s" % subject[:40])
v = g.check(run_dir("not-leak-own", leak="A non-draft pull request runs the Linux share and the macOS share alike."))
check(v["void"], False, "nor, beside blind.py's own DRAFT, is a non-draft pull request")

v = g.check(run_dir("halfvoid", void_rows=2))
check(checks(v), ["half-void", "pairs"], "a protocol with 2 of its 2 scored rows void by the bench's rule is void")
v = g.check(run_dir("onevoid", void_rows=1))
check((checks(v), any(r["check"] == "half-void" for r in v["reasons"])), (["pairs"], False),
      "exactly half a protocol's rows void (1 of 2) is no half-void, yet the void row's pair is never scored")

v = g.check(run_dir("swap", swap=True))
check(checks(v), ["pairs"], "a copy keyed to one protocol whose text is the other side's design is void, on the pairs")
v = g.check(run_dir("ended", ended="exit 143"))
check(checks(v), ["pairs"], "a keyed side whose run did not end success is void, on the pairs")

d = run_dir("stray")
write(os.path.join(d, "designs", "blind", "strip-log.json"), "{}")
check(checks(g.check(d)), ["blinding"], "a strip log beside the blinded copies (its counts tell them apart) is void")
d = run_dir("nokey")
os.remove(os.path.join(d, "key", "blind-key.json"))
check(checks(g.check(d)), ["blinding"], "blinded copies with no key are void")

print("== voidgate: the record, and who may silence a check")
d = run_dir("norows")
os.remove(os.path.join(d, "results.jsonl"))
check(checks(g.check(d)), ["record"], "a run with no results.jsonl is void, never passed")
d = run_dir("torn")
with open(os.path.join(d, "results.jsonl"), "a") as f:
    f.write("{not json\n")
check(checks(g.check(d)), ["record"], "a results line that does not read is void")
d = run_dir("silenced", papers=False)
write(os.path.join(d, "gate.json"), json.dumps({"council": []}))
check(checks(g.check(d)), ["council", "pairs", "record"], "gate.json naming no council cannot silence a council the rows show "
      "ran, and an empty declaration beside council rows is no declaration")
for n, bad in enumerate(({}, ["principal"], {"council": ["principle"]})):
    d = run_dir("baddecl-%d" % n, papers=False)
    for case in ("road", "lanes"):
        shutil.rmtree(os.path.join(d, "designs", "raw", "%s-principal-r1" % case, "folder"))
    path = os.path.join(d, "results.jsonl")
    write(path, "".join(json.dumps(dict(json.loads(x), council={"ran": False})) + "\n" for x in open(path)))
    write(os.path.join(d, "gate.json"), json.dumps(bad))
    check(checks(g.check(d)), ["record"], "a gate.json that declares nothing (%s) never passes a never-started council"
          % json.dumps(bad))
d = run_dir("declared", papers=False)
for case in ("road", "lanes"):
    shutil.rmtree(os.path.join(d, "designs", "raw", "%s-principal-r1" % case, "folder"))
path = os.path.join(d, "results.jsonl")
rows = [dict(json.loads(x), council={"ran": False}) for x in open(path)]
write(path, "".join(json.dumps(r) + "\n" for r in rows))
v = g.check(d)
check((checks(v), "the council never ran" in v["reasons"][0]["what"]), (["council", "pairs"], True),
      "declared in gate.json, a council that never started is void")
os.remove(os.path.join(d, "gate.json"))
check(checks(g.check(d)), ["record"], "rows carrying a council record with no gate.json are void: a never-started "
      "council and a control's empty record read alike")
d = run_dir("undeclared", gate=False)
check(checks(g.check(d)), ["record"], "even a run whose council answered owes its gate.json")

print("== voidgate: a build's council review")
d = os.path.join(T, "builds")
review = lambda st: {"ran": True, "rounds": [{"arms": {"codex": {"state": st}}}]}   # noqa: E731
rows = [{"task": "t1", "case": "t1", "kind": "build", "protocol": "principal", "rep": 1, "void": False,
         "council_review": review("refused"), "cost_list": 9},
        {"task": "t1", "arm": "opus:high", "rep": 1, "void": False, "cost_list": 1},
        {"task": "t2", "case": "t2", "kind": "build", "protocol": "principal", "rep": 1, "void": False,
         "council_review": review("refused"), "cost_list": 9},
        {"task": "t2", "arm": "opus:high", "rep": 1, "void": True, "cost_list": 1}]
write(os.path.join(d, "results.jsonl"), "".join(json.dumps(r) + "\n" for r in rows))
write(os.path.join(d, "plan.json"), json.dumps([["t%d.json" % i, "build", p, 1] for i in (1, 2)
                                                 for p in ("control", "principal")]))
v = g.check(d)
check(checks(v), ["council"], "builds whose council review answered in no round are void")
check(v["spend"]["by_protocol"], {"control": 2.0, "principal": 18.0},
      "a builder bench's own row (no protocol) is scored as the plan's control, its spend with it")
rows[0]["council_review"] = review("ok")
write(os.path.join(d, "results.jsonl"), "".join(json.dumps(r) + "\n" for r in rows))
check(g.check(d)["void"], False, "one answered review is a council that ran; the control's 1 void of 2 is not half")

print("== the writers it guards")
d = run_dir("w-void", papers=False)
rc, out, _err = cli(BENCH, "void-check", d)
check((rc, out.startswith("VOID ")), (3, True), "bench void-check on a void run exits 3, its own code, never 1")
rep = open(os.path.join(d, g.REPORT)).read()
check((rep.startswith(g.REPORT_HEAD), "## What broke" in rep, "Needs:" in rep, "## The spend so far" in rep,
       "➤" in rep), (True, True, True, True, False),
      "VOID.md says what broke, what each blocker needs and the spend so far, and holds no scoring item")
doc = os.path.join(T, "w-void-doc.md")
rc, _out, _err = cli(BENCH, "score-doc", d, "--doc", doc)
check((rc, os.path.exists(doc)), (3, False), "score-doc on a void run writes no doc and exits 3")
rc, out, err = cli(BENCH, "table", os.path.join(d, "results.jsonl"))
check((rc, out, err.startswith("VOID ")), (3, "", True), "bench table on a void run prints no table, exits 3")

d = run_dir("w-pass")
earlier = g.REPORT_HEAD + "\n\nan earlier verdict\n"
write(os.path.join(d, g.REPORT), earlier + g.DIGEST % g.digest(earlier) + "\n")
rc, out, _err = cli(BENCH, "score-doc", d, "--doc", os.path.join(T, "w-pass-doc.md"))
text = open(os.path.join(T, "w-pass-doc.md")).read() if rc == 0 else ""
check((rc, text.count("➤ Answer:"), "[Design A](w-pass/designs/blind/lanes/A.md)" in text),
      (0, 2, True), "score-doc on a clean run writes one item per pair, its copies linked from the doc")
check(os.path.exists(os.path.join(d, g.REPORT)), False, "a pass removes the VOID.md the gate wrote earlier")
rc, _out, _err = cli(BENCH, "score-doc", d, "--doc", os.path.join(T, "w-pass-doc.md"))
check(rc, 2, "score-doc never writes over a doc that is there (it may hold answers)")
write(os.path.join(d, g.REPORT), "# the owner's own notes\n")
g.gate(d, stream=open(os.devnull, "w"))
check(os.path.exists(os.path.join(d, g.REPORT)), True, "a VOID.md the gate did not write stays")

print("== more of what the gate must and must not refuse")
d = run_dir("ghost")
for lab in "AB":
    write(os.path.join(d, "designs", "blind", "ghost", "%s.md" % lab), blinded(lab, "ghost", CONTROL))
v = g.check(d)
check((checks(v), "ghost: copied under designs/blind/ but not in the key" in v["reasons"][0]["what"]), (["pairs"], True),
      "a copied pair the key does not name is void")
for n, k in enumerate(({"seed": 1}, {"seed": 1, "cases": []})):
    d = run_dir("keyless-%d" % n)
    write(os.path.join(d, "key", "blind-key.json"), json.dumps(k))
    check(checks(g.check(d)), ["pairs"], "a key naming no case is void: %s" % json.dumps(k))
d = run_dir("dotfile")
write(os.path.join(d, "designs", "blind", "road", ".DS_Store"), "x")
check(g.check(d)["void"], False, "a dot-file beside the copies (a Finder .DS_Store) is no stray")

d = run_dir("reps")   # r2 of each protocol written first, as a parallel drive appends; the copies are r1's
plan = json.load(open(os.path.join(d, "plan.json")))
rows = [json.loads(x) for x in open(os.path.join(d, "results.jsonl"))]
r2 = [dict(r, rep=2) for r in rows]
for r in r2:
    src = os.path.join(d, "designs", "raw", "%s-%s-r1" % (r["case"], r["protocol"]))
    shutil.copytree(src, src[:-1] + "2")
    write(os.path.join(src[:-1] + "2", "doc.md.txt"), "# other\n\nA rep whose design says other things at length.\n")
write(os.path.join(d, "results.jsonl"), "".join(json.dumps(r) + "\n" for r in r2 + rows))
write(os.path.join(d, "plan.json"), json.dumps(plan + [e[:3] + [2] for e in plan]))
check(g.check(d)["void"], False, "with two scored reps, a copy is judged against the rep it was drawn from")
key = json.load(open(os.path.join(d, "key", "blind-key.json")))
for side in key["cases"]["road"].values():
    side["rep"] = 2
write(os.path.join(d, "key", "blind-key.json"), json.dumps(key))
check(checks(g.check(d)), ["pairs"], "a key that names rep 2 for copies drawn from rep 1 is void")

d = os.path.join(T, "reruns")
rows = [{"task": "t1", "arm": "opus:high", "rep": 1, "void": True, "ended": "exit 143", "cost_list": 1},
        {"task": "t1", "case": "t1", "kind": "build", "protocol": "principal", "rep": 1, "void": False, "cost_list": 5},
        {"task": "t1", "arm": "opus:high", "rep": 1, "void": False, "ended": "success", "cost_list": 2}]
write(os.path.join(d, "results.jsonl"), "".join(json.dumps(r) + "\n" for r in rows))
write(os.path.join(d, "plan.json"), json.dumps([["t1.json", "build", "control", 1], ["t1.json", "build", "principal", 1]]))
picked = g.scored(rows, json.load(open(os.path.join(d, "plan.json"))))
check(sorted((p, r["cost_list"]) for r, p, _k in picked), [("control", 2), ("principal", 5)],
      "a re-run of a builder control row is the one scored, not the failed run before it")
rows = [{"task": "t1", "arm": "opus:high", "rep": 1, "void": False, "cost_list": 1},
        {"task": "t1", "arm": "sonnet:high", "rep": 1, "void": True, "cost_list": 6},
        {"task": "t2", "arm": "opus:high", "rep": 1, "void": False, "cost_list": 1}]
plan = [["t%d.json" % i, a, 1] for i in (1, 2) for a in ("opus:high", "sonnet:high")]
picked = g.scored(rows, plan)
check(sorted((r["task"], p) for r, p, _k in picked), [("t1", "opus:high"), ("t1", "sonnet:high"), ("t2", "opus:high")],
      "a builder row matched by its own arm never fills a missing arm's entry")
d = os.path.join(T, "builder-half")
write(os.path.join(d, "results.jsonl"), "".join(json.dumps(r) + "\n" for r in rows))
write(os.path.join(d, "plan.json"), json.dumps(plan))
check(checks(g.check(d)), ["half-void"], "so the arm whose one row is void reads 1 of 1, void")
write(os.path.join(d, "results.jsonl.started"), "s1\ns2\n")
check(g.check(d)["spend"]["unrowed"], 2, "runs started that wrote no row are counted beside the spend")

d = run_dir("foreign", papers=False)
write(os.path.join(d, g.REPORT), "# the owner's own notes\n")
g.gate(d, stream=open(os.devnull, "w"))
check((open(os.path.join(d, g.REPORT)).read(), open(os.path.join(d, "VOID.gate.txt")).readline().strip()),
      ("# the owner's own notes\n", g.REPORT_HEAD), "a void verdict never writes over a VOID.md the gate did not write")
rc, _out, err = cli(BENCH, "void-check", os.path.join(T, "no", "such", "run"))
check((rc, "no folder" in err), (2, True), "a mistyped run folder is a usage error, exit 2, never a crash")

print("== round 2: what the blinding changed, what blind.py rewrites, what a load may do")
d = run_dir("subject")
line = "S1 ships a first version with the reader only, and the writer after it."
for f in (os.path.join(d, "designs", "raw", "road-principal-r1", "doc.md.txt"),
          os.path.join(d, "designs", "blind", "road", "A.md")):
    write(f, open(f).read() + line + "\n")
check(g.check(d)["void"], False, "a design's own line naming a first version (as written in its design) is no tell")
d = run_dir("rewritten", leak="S1 ships the first version's rule with the reader only, and the writer after it.")
check(checks(g.check(d)), ["blinding"], "the same words on a line the blinding changed are a tell")
d = run_dir("diamond", leak="\u25c6 The queue keeps each entry until its run has ended, and the asker reads it.")
v = g.check(d)
check((checks(v), "holds what blind.py's normalise rewrites" in v["reasons"][0]["what"]), (["blinding"], True),
      "a copy still holding what blind.py's normalise rewrites (the synthesis's change marks) is void")
d = run_dir("exits")
write(os.path.join(d, "blind.py"), "import sys\nsys.exit(0)\n")
rc, out, _err = cli(BENCH, "void-check", d)
check((rc, out.startswith("VOID ")), (3, True), "a blind.py that exits 0 as it loads voids the run, never ends the gate")

rows = [{"task": "t1", "arm": "opus:high", "rep": 1, "void": False, "cost_list": 1},
        {"task": "t1", "arm": "sonnet:high", "rep": 1, "void": True, "cost_list": 6},
        {"task": "t2", "arm": "opus:high", "rep": 1, "void": False, "cost_list": 1},
        {"task": "t2", "arm": "haiku:low", "rep": 1, "void": False, "cost_list": 1}]
plan = [["t%d.json" % i, a, 1] for i in (1, 2) for a in ("opus:high", "sonnet:high")]
check(sorted((r["task"], p) for r, p, _k in g.scored(rows, plan)),
      [("t1", "opus:high"), ("t1", "sonnet:high"), ("t2", "opus:high")],
      "on a builder plan a row of an arm off the plan is not scored as a missing arm")
rows = [{"task": "t1", "arm": "opus:high", "rep": 1, "void": True, "cost_list": 1},
        {"task": "t1", "case": "t1", "kind": "build", "protocol": "principal", "rep": 1, "void": False, "cost_list": 5},
        {"task": "t1", "arm": "haiku:low", "rep": 1, "void": False, "cost_list": 1}]
plan = [["t1.json", "build", "control", 1], ["t1.json", "build", "principal", 1]]
check([p for _r, p, _k in g.scored(rows, plan)], ["principal"],
      "beside a stray arm, no protocol-less row stands in for the control")
rows[2]["arm"] = "opus:high"
check(g.spend(rows, g.scored(rows, plan))["by_protocol"], {"control": 2.0, "principal": 5.0},
      "a superseded control row's spend is the control's, not its arm's")

d = os.path.join(T, "tables")
write(os.path.join(d, "a.jsonl"), json.dumps({"task": "t1", "arm": "x:y", "rep": 1, "void": True}) + "\n")
write(os.path.join(d, "b.jsonl"), json.dumps({"task": "t1", "arm": "x:y", "rep": 1, "void": False, "hidden": "all",
      "hidden_pass": 1, "hidden_total": 1, "suite_green": True, "stable_lost_n": 0, "cost_list": 1, "wall_s": 60,
      "diff_lines": 1, "ended": "success"}) + "\n")
rc_a, _o, _e = cli(BENCH, "table", os.path.join(d, "a.jsonl"))
rc_b, _o, _e = cli(BENCH, "table", os.path.join(d, "b.jsonl"))
check((rc_a, rc_b, os.path.exists(os.path.join(d, "VOID.a.md"))), (3, 0, True),
      "two rows files in one folder: each its own report, and one's pass removes none of the other's")
rc, _o, err = cli(BENCH, "table", os.path.join(d, "resluts.jsonl"))
check((rc, os.path.exists(os.path.join(d, "VOID.resluts.md"))), (2, False),
      "bench table on a mistyped file is a usage error, exit 2, and writes no report")

print("== round 3: stray arms, typos, a normalise that exits, a design's own words")
d = os.path.join(T, "strays")
rows = []
for c in ("t1", "t2"):
    rows += [{"task": c, "arm": "opus:high", "rep": 1, "void": True, "cost_list": 1},
             {"task": c, "case": c, "kind": "build", "protocol": "principal", "rep": 1, "void": False, "cost_list": 5,
              "council_review": review("ok")},
             {"task": c, "arm": "haiku:low", "rep": 1, "void": False, "cost_list": 1}]
write(os.path.join(d, "results.jsonl"), "".join(json.dumps(r) + "\n" for r in rows))
write(os.path.join(d, "plan.json"), json.dumps([["%s.json" % c, "build", p, 1] for c in ("t1", "t2")
                                                 for p in ("control", "principal")]))
v = g.check(d)
check((checks(v), "rows of haiku:low, opus:high stand where the plan's control has no scored row" in v["reasons"][0]["what"]),
      (["record"], True), "a control the gate cannot place among two arms' rows is a record reason, never dropped")
rc, _o, _e = cli(BENCH, "void-check", d, "--results", os.path.join(d, "resluts.jsonl"))
check((rc, os.path.exists(os.path.join(d, "VOID.resluts.md"))), (2, False),
      "void-check on a mistyped --results is a usage error, exit 2, and writes no report")
d = run_dir("collide", papers=False)
shutil.copy(os.path.join(d, "results.jsonl"), os.path.join(d, "gate.jsonl"))
g.gate(d, os.path.join(d, "gate.jsonl"), stream=open(os.devnull, "w"))
os.remove(os.path.join(d, "gate.jsonl"))
check(os.path.exists(os.path.join(d, "VOID.gate.md")), True, "a rows file named gate.jsonl gets its own report")
d2 = run_dir("collide-pass")
shutil.copy(os.path.join(d, "VOID.gate.md"), os.path.join(d2, "VOID.gate.md"))
g.gate(d2, stream=open(os.devnull, "w"))
check(os.path.exists(os.path.join(d2, "VOID.gate.md")), True, "results.jsonl's pass removes no other rows file's report")
d = run_dir("norm-exits", papers=False)
write(os.path.join(d, "blind.py"), BLIND_PY + "import sys\ndef normalise(text):\n    sys.exit(0)\n")
rc, out, _e = cli(BENCH, "void-check", d)
check((rc, out.startswith("VOID ")), (3, True), "a normalise that exits 0 is a failure to judge, never the gate's exit")
d = run_dir("of-design", leak="Changed from the first version of this design: the road opens once every host says so.",
            blind_py=BLIND_NARROW)
v = g.check(d)
check((checks(v), any("names an earlier version of itself" in r["what"] for r in v["reasons"])), (["blinding"], True),
      "a changed line naming the first version of this design is a tell")
d = run_dir("dataclass")
write(os.path.join(d, "blind.py"), "from dataclasses import dataclass\n" + BLIND_PY + "@dataclass\nclass X:\n    a: 'int' = 0\n")
check(g.check(d)["void"], False, "a blind.py with a dataclass loads as it would on import: no false void")

print("== the finish review: what the gate still passed")
picked = [({"case": "t%d" % i, "void": True}, "principal", "build") for i in (1, 2)] + \
         [({"case": "c%d" % i}, "principal", "design") for i in (1, 2)]
check([r["what"].split(":")[0] for r in g.check_half_void(picked)], ["principal (build)"],
      "a kind wholly void is half-void though the protocol's other kind is clean")
d = run_dir("zero-rows")
path = os.path.join(d, "results.jsonl")
write(path, "".join(x for x in open(path) if '"principal"' not in x))
shutil.rmtree(os.path.join(d, "designs", "blind"))
shutil.rmtree(os.path.join(d, "key"))
v = g.check(d)
check((checks(v), any("the council never started" in r["what"] for r in v["reasons"])), (["council"], True),
      "a declared council protocol that wrote no row at all is void: the council never started")
d = os.path.join(T, "lone-arm")
rows = [{"task": "t1", "arm": "opus:high", "rep": 1, "void": False, "cost_list": 1},
        {"task": "t1", "case": "t1", "kind": "build", "protocol": "principal", "rep": 1, "void": False, "cost_list": 5,
         "council_review": review("ok")}] + \
       [{"task": c, "arm": "opus:high", "rep": 1, "void": True, "cost_list": 1} for c in ("t2", "t3")]
write(os.path.join(d, "results.jsonl"), "".join(json.dumps(r) + "\n" for r in rows))
write(os.path.join(d, "plan.json"), json.dumps([["%s.json" % c, "build", p, 1] for c in ("t1", "t2", "t3")
                                                 for p in ("control", "principal")]))
write(os.path.join(d, "gate.json"), json.dumps({"council": ["principal"]}))
v = g.check(d)
check((checks(v), sum("which entry they ran cannot be told" in r["what"] for r in v["reasons"])), (["half-void"], 0),
      "one arm's rows beside a protocol that labels its own take the control's entry, and their void rows count")
write(os.path.join(d, "plan.json"), json.dumps([["%s.json" % c, "build", p, 1] for c in ("t1", "t2", "t3")
                                                 for p in ("control", "sr", "principal")]))
v = g.check(d)
check(("record" in checks(v), sum("which entry they ran cannot be told" in r["what"] for r in v["reasons"])), (True, 3),
      "one arm's rows facing two free plan entries are a record reason, never dropped")
d = run_dir("one-council")
st = os.path.join(d, "designs", "raw", "lanes-principal-r1", "folder", "council", "state.json.txt")
write(st, json.dumps({"labels": {"papers": {}}, "receipt": {"states": {"codex": "refused"}}}))
v = g.check(d)
check((checks(v), any("had no council" in r["what"] and r["what"].startswith("lanes") for r in v["reasons"])),
      (["pairs"], True), "a pair whose council side had no council in its own case is never scored")
v = g.check(run_dir("no-blind", blind_py=False))
check((checks(v), any("cannot be run again" in r["what"] for r in v["reasons"])), (["blinding"], True),
      "blinded copies with no blind.py to run the bench's refusal again are void")
d = run_dir("blind-sibling", blind_py="import blindlib\nfrom blindlib import *\n")
write(os.path.join(d, "blindlib.py"), BLIND_PY)
check(g.check(d)["void"], False, "a blind.py importing a module from its own folder loads, as it would when run")
d = run_dir("marks")
f = os.path.join(d, "designs", "blind", "road", "A.md")
write(f, open(f).read() + "\n> *[a line naming how this design was made, removed for blinding]*\n")
check(checks(g.check(d)), ["blinding"], "a case whose copies hold unlike counts of the marker line is void")
d = run_dir("owner-note", papers=False)
g.gate(d, stream=open(os.devnull, "w"))
with open(os.path.join(d, g.REPORT), "a") as f:
    f.write("\n> **Owner:** agreed, rerun after the fix\n")
g.gate(d, stream=open(os.devnull, "w"))
check(("Owner:" in open(os.path.join(d, g.REPORT)).read(), os.path.exists(os.path.join(d, "VOID.gate.txt"))),
      (True, True), "an owner's note in the gate's VOID.md makes it the owner's: never written over")
write(os.path.join(d, "designs", "raw", "lanes-principal-r1", "folder", "council", "state.json.txt"),
      json.dumps({"labels": {"papers": {"A": "codex"}}}))
write(os.path.join(d, "designs", "raw", "road-principal-r1", "folder", "council", "state.json.txt"),
      json.dumps({"labels": {"papers": {"A": "codex"}}}))
g.gate(d, stream=open(os.devnull, "w"))
check("Owner:" in open(os.path.join(d, g.REPORT)).read(), True, "nor removed when the run passes")
with open(os.path.join(d, "VOID.gate.txt"), "a") as f:
    f.write("\n> **Owner:** and this one too\n")
write(os.path.join(d, "designs", "raw", "lanes-principal-r1", "folder", "council", "state.json.txt"), "{}")
g.gate(d, stream=open(os.devnull, "w"))
check(("and this one too" in open(os.path.join(d, "VOID.gate.txt")).read(),
       os.path.exists(os.path.join(d, "VOID.gate.2.txt"))), (True, True),
      "nor is a VOID.gate.txt the owner wrote in: the next report takes the next free name")
d = os.path.join(T, "labelled")
rows = [{"task": c, "case": c, "kind": "build", "protocol": "control", "rep": 1, "void": False} for c in ("t1", "t2")] + \
       [{"task": "t2", "case": "t2", "kind": "build", "protocol": "sr", "rep": 1, "void": False},
        {"task": "t1", "arm": "opus:high", "rep": 1, "void": False}]
plan = [["%s.json" % c, "build", p, 1] for c in ("t1", "t2") for p in ("control", "sr")]
check(sorted((case_of_r, p) for case_of_r, p in ((g.case_of(r), p) for r, p, _k in g.scored(rows, plan))),
      [("t1", "control"), ("t2", "control"), ("t2", "sr")],
      "an unlabelled row never stands in for a protocol that labels its own rows")
d = os.path.join(T, "builder-council")
write(os.path.join(d, "results.jsonl"), "".join(json.dumps(r) + "\n" for r in (
    {"task": "t1", "arm": "opus:high", "rep": 1, "void": False},
    {"task": "t1", "arm": "council:xhigh", "rep": 1, "void": False, "council_review": review("ok")})))
write(os.path.join(d, "plan.json"), json.dumps([["t1.json", "opus:high", 1], ["t1.json", "council:xhigh", 1]]))
write(os.path.join(d, "gate.json"), json.dumps({"council": ["council:xhigh"]}))
check(g.check(d)["reasons"], [], "a declared council arm on a builder plan whose review answered passes")
d = run_dir("lazy-sibling", blind_py=BLIND_PY.replace("def normalise(text):\n", "def normalise(text):\n    import blindhelp\n"))
write(os.path.join(d, "blindhelp.py"), "X = 1\n")
check(g.check(d)["void"], False, "a normalise importing a sibling module lazily finds it, as at load")
d = run_dir("torn-spend")
with open(os.path.join(d, "results.jsonl"), "a") as f:
    f.write("{torn\n")
v = g.check(d)
check((v["spend"]["list"], v["spend"]["unread"], "1 line of the rows file did not read" in g.report_text(d, v)),
      (16.0, 1, True), "a torn rows file's report still states the spend of every row that reads")
d = run_dir("bad-rep")
write(os.path.join(d, "plan.json"), json.dumps([["cases/road.json", "design", "control", "r1"]]))
check(checks(g.check(d)), ["record"], "a plan rep that is no whole number is a record reason, never a crash")
d = os.path.join(T, "no-run")
os.makedirs(d)
rc, _o, _e = cli(BENCH, "void-check", d)
rc2, _o, _e = cli(os.path.join(HERE, "voidgate.py"), d, "--results", os.path.join(d, "resluts.jsonl"))
check((rc, rc2, os.listdir(d)), (2, 2, []), "a folder of no run, or a mistyped --results, is a usage error and no report")

print("== the real records")
replays = sorted(os.path.join(RECORDS, x, "void-replay.json") for x in (os.listdir(RECORDS) if os.path.isdir(RECORDS)
                                                                         else ()))
replays = [x for x in replays if os.path.isfile(x)]
if not replays:
    print("  skip: no run record with a void-replay.json in this checkout (they are private)")
for spec_path in replays:
    src = os.path.dirname(spec_path)
    for n, spec in enumerate(json.load(open(spec_path))):
        rep = os.path.join(T, "record-%s-%d" % (os.path.basename(src), n))
        shutil.copytree(src, rep)
        for a, b in spec.get("swap", ()):
            shutil.copy(os.path.join(rep, a), os.path.join(rep, b))
        v = g.check(rep)
        check(checks(v), sorted(spec["expect"]), spec["name"])
        for text in spec.get("contains", ()):
            check(any(text in r["what"] for r in v["reasons"]), True, "%s: a reason says %r" % (spec["name"][:40], text))
        if "spend" in spec:
            check(round(v["spend"]["list"], 2), spec["spend"], "%s: the spend so far" % spec["name"][:40])
        if spec.get("score_doc") is False:
            doc = os.path.join(T, "record-doc-%d.md" % n)
            rc, _out, _err = cli(BENCH, "score-doc", rep, "--doc", doc)
            check((rc, os.path.exists(doc), os.path.exists(os.path.join(rep, g.REPORT))), (3, False, True),
                  "%s: score-doc writes VOID.md and no scoring item" % spec["name"][:40])

shutil.rmtree(T, ignore_errors=True)
print("all passed" if not fails else "%d failed" % fails)
sys.exit(1 if fails else 0)
