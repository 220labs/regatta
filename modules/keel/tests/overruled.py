"""Closed overrule table and CLI contracts. Run through overruled.sh, with scratch config and HOME."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

B, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(B.parent / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, str(Path(find_core.hooks()).parent / "tests"))
import own_config  # noqa: E402
own_config.own(T, "overruled.sh")
loader = importlib.machinery.SourceFileLoader("overrule_keel", str(B / "keel"))
k = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(k)

DOC = """# T

@ITEM@ Which road**%s
  - A — a cron job
  - B — a launchd agent
  - C — nothing
%s
  Reversible: yes

  ➤ Recommended: %s

  @BOX@
  %s

  > **Applied.** Stood 2026-12-01: no objection by 2026-12-01 10:05 PST — %s
%s
## Next
"""
NOOPT = """# T

@ITEM@ Ship it?** (yes or no)

  Reversible: yes

  ➤ Recommended: yes

  @BOX@
  %s

  > **Applied.** Stood 2026-12-01: no objection by 2026-12-01 10:05 PST — yes

## Next
"""
# the fixture's item head and box line are put together here, so this file holds no line an ask scanner reads as open
DOC, NOOPT = (t.replace("@ITEM@", "- **" + "D1" + " \u2014").replace("@BOX@", "\u27a4 " + "Answer:") for t in (DOC, NOOPT))
A = "A — the simplest"
# (group, the box, the stood recommendation, replies after the stand line, expected)
ROWS = [
    ("the box is empty", "", A, "", "stood"),
    # closed shapes that read the recorded pick: stood
    ("closed, the recorded pick", "A", A, "", "stood"),
    ("closed, the recorded pick", "**A**", A, "", "stood"),
    ("closed, the recorded pick", "a", A, "", "stood"),
    ("closed, the recorded pick", "Option A", A, "", "stood"),
    ("closed, the recorded pick", "A, please", A, "", "stood"),
    ("closed, the recorded pick", "A for now", A, "", "stood"),
    ("closed, the recorded pick", "go with A", A, "", "stood"),
    ("closed, the recorded pick", "A, not B", A, "", "stood"),
    ("closed, the recorded pick", "The choice is A.", A, "", "stood"),
    ("closed, the recorded pick", "as recommended", A, "", "stood"),
    ("closed, the recorded pick", "= recommended (accept all)", A, "", "stood"),
    ("closed, the recorded pick", "ok", A, "", "stood"),
    # closed shapes that read another pick: overruled, the build's move
    ("closed, another pick", "B", A, "", "overruled"),
    ("closed, another pick", "**B**", A, "", "overruled"),
    ("closed, another pick", "go with B", A, "", "overruled"),
    ("closed, another pick", "B, not A", A, "", "overruled"),
    ("closed, another pick", "The choice is B.", A, "", "overruled"),
    ("closed, another pick", "I'd take C", A, "", "overruled"),
    # round-2 finding 1: another letter with no listed verb
    ("finding 1", "Switch to B", A, "", "hold"),
    ("finding 1", "Actually B", A, "", "hold"),
    ("finding 1", "No, B", A, "", "hold"),
    ("finding 1", "I think B", A, "", "hold"),
    ("finding 1", "Make it B", A, "", "hold"),
    # round-2 finding 2: a prose pick beside a leading letter
    ("finding 2", "B, keep A as a fallback", A, "", "hold"),
    # round-2 finding 3: a stood recommendation with a rationale reads no letter: never stood with words in the box
    ("finding 3", "", "A (simplest)", "", "stood"),
    ("finding 3", "A", "A (simplest)", "", "overruled"),
    ("finding 3", "B", "A (simplest)", "", "overruled"),
    ("finding 3", "A", "**A** (skipping x)", "", "overruled"),
    ("finding 3", "A", "A because simpler", "", "overruled"),
    ("finding 3", "as recommended", "A (simplest)", "", "hold"),
    ("finding 3", "A", "A now; B the week A proves leaky", "", "overruled"),
    ("finding 3", "A", "A (simplest)", "  > **Applied.** Built on A.\n", "stood"),
    # round-2 finding 4: a record is the last reply, whole
    ("finding 4", "B", A, "  > **Applied.** Built on B.\n", "stood"),
    ("finding 4", "B", A, "  > **Applied.** Built on B.\n  > Then reverted to A\n", "overruled"),
    ("finding 4", "B", A, "  > **Applied.** Built on B: reverted to A\n", "overruled"),
    ("finding 4", "B", A, "  > **Applied.** Built on B, wait for CI\n", "overruled"),
    ("finding 4", "B", A, "  > **Done.** Built on B.\n", "overruled"),
    ("finding 4", "B", A, "  > **Applied.** Redone with the launchd agent, option B\n", "overruled"),
    ("finding 4", "B", A, "  ```\n  > **Applied.** Built on B.\n  ```\n", "overruled"),
    ("finding 4", "A", A, "  > **Applied.** Built on B.\n", "overruled"),
    ("finding 4", "A", A, "  > **Applied.** Built on B.\n\n  > **Applied.** Built on A.\n", "stood"),
    ("finding 4", "B", A, "  > **Applied.** Built on D.\n", "overruled"),
    ("finding 4", "A", A, "  > **Done.** S3 landed.\n", "overruled"),
    # round-2 finding 5: a sentence-initial article
    ("finding 5", "A better fit is B", A, "", "hold"),
    # other prose: a hold, the owner's letter owed
    ("prose", "B?", A, "", "hold"),
    ("prose", "not sure yet", A, "", "hold"),
    ("prose", "A or B", A, "", "hold"),
    ("prose", "A, but cap it at 7 days", A, "", "hold"),
    ("prose", "B. Redesign.", A, "", "hold"),
    ("prose", "I don't think we should use B", A, "", "hold"),
]
ROWS += [
    ("intake's lines skipped", "A", A, "  > **Reopened.** no listed option picked — x\n", "stood"),
    ("intake's lines skipped", "A", A, "  > **Reopened.** no listed option picked — x\n  > **Picked.** A — x\n", "stood"),
    ("intake's lines skipped", "B", A, "  > **Reopened.** no listed option picked — x\n  > **Picked.** B — x\n", "overruled"),
    ("owner's dated reply", "", A, "  > **@OWNER@, 2026-12-05:** switch to B\n", "hold"),
    ("owner's dated reply", "A", A, "  > **@OWNER@, 2026-12-05:** keep A\n", "hold"),
]
SET_ROWS = [
    ("a set", "A + C", "A + C", "", "stood"),
    ("a set", "A, C", "A + C", "", "stood"),
    ("a set", "B", "A + C", "", "overruled"),
    ("a set", "B", "A + C", "  > **Applied.** Built on B.\n", "stood"),
    ("a set", "A + B", "A + C", "  > **Applied.** Built on A + B.\n", "stood"),
    ("a set", "all of them", "A + C", "", "hold"),
]


def document(box="", after="", rec=A, marked=False):
    return DOC % ("", "\n  Pick: any\n" if marked else "", rec, box, rec, after.replace("@OWNER@", k.OWNER))


def verdict(text, box=None):
    lines, items, _ = k.parse(text)
    return k.stood_answer(items[0], lines, box=box)[0]


rows = [(document(box, after, rec), None, want) for _, box, rec, after, want in ROWS]
rows += [(document(box, after, rec, marked=True), None, want) for _, box, rec, after, want in SET_ROWS]
rows += [(NOOPT % box, None, want) for box, want in (("", "stood"), ("no", "hold"))]
rows += [(document(), box, want) for box, want in (("B", "overruled"), ("see my note", "hold"))]
rows += [(document("B").replace("  > **Applied.** Stood", "  > **Done.** Stood"), None, None)]
assert len(rows) == 67
for text, box, want in rows:
    got = verdict(text, box)
    assert got == want, (text, box, want, got)
print("  ok   overrule table: 67 rows, 0 off the table")

for rec, marked, want in (("A", False, "A"), ("**B** — why", False, "B"), ("A (simplest)", False, ""),
                          ("A if it fits", False, ""), ("D", False, ""), ("B", True, "B"),
                          ("A + C", True, ""), ("none", True, "")):
    it = k.parse(document(rec=rec, marked=marked))[1][0]
    assert k.pick_letter(it) == want, (rec, marked, want)
print("  ok   pick_letter keeps its single-letter output for ordinary and marked items")

# Records outside the item's reply span never release it; bookkeeping is skipped, fences do not truncate it.
assert verdict(document("B", "## Next\n  > **Applied.** Built on B.\n")) == "overruled"
assert verdict(document("B", "Open feedback\n  > **Applied.** Built on B.\n")) == "overruled"
assert verdict(document("B", "  ```\n## Fake heading\n  ```\n  > **Applied.** Built on B.\n")) == "stood"
assert verdict(document("B", "  > **Design pass.** refreshed\n")) == "overruled"
assert verdict(document("none", "  > **Applied.** Built on none.\n", "none", marked=True)) == "stood"
for record in ("C + A", "A + A", "A + D"):
    assert verdict(document("A + C", "  > **Applied.** Built on %s.\n" % record, "A + C", marked=True)) == "overruled"
reply = "  > **%s, 2026-12-05:** keep A\n" % k.OWNER
kept = document("A", reply).replace(reply, "").replace("  > **Applied.** Stood", reply + "  > **Applied.** Stood")
assert verdict(kept) == "stood"   # the dated reply is kept above the record, as the hold's reason asks
owner_quote = "  > %s reverted it to A\n" % k.OWNER
assert verdict(document("B", "  > **Applied.** Built on B.\n" + owner_quote)) == "overruled"
print("  ok   only the last whole record in the item's unfenced reply span counts")

repo = T / "overrule-repo"
subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)


def git(*args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, text=True, capture_output=True).stdout.strip()


def cli(*args):
    return subprocess.run([str(B / "keel"), *args], cwd=repo, capture_output=True, text=True)


def status(want):
    r = cli("status", "--json", "--no-fetch", "docs/design.md")
    assert r.returncode == 0, (r.stdout, r.stderr)
    st = json.loads(r.stdout)
    assert st["verdict"] == want, st
    return st


def landing(prefix):
    r = cli("landing", str(repo))
    assert r.returncode == 1 and any(l.startswith(prefix + ": docs/design.md — D1") for l in r.stdout.splitlines()), r
    assert not git("status", "--porcelain"), "landing wrote state"


git("commit", "-q", "--allow-empty", "-m", "init")
git("remote", "add", "origin", "https://github.com/test/overrule.git")
git("checkout", "-q", "-b", "claude/overrule")
doc = repo / "docs/design.md"
doc.parent.mkdir()
doc.write_text(document("B"))
git("add", "docs/design.md")
git("commit", "-qm", "a hand-written stand line, no stand commit")
status("answered")
print("  ok   status --json: no stand commit is not judged")
doc.write_text(document("B") + "\n")
git("commit", "-qam", "the stand", "-m", "Stood-By: autofinish")
st = status("overruled")
assert st["overruled"] == ["D1"] and "stood on A, the box picks B" in st["reason"], st
assert st["review"]["phrase"].endswith(", overruled"), st
landing("overruled")
with patch.object(k, "fetch"):
    try:
        k.stand(doc)
    except k.Stop as e:
        assert "never stands" in str(e) and "Built on B." in str(e), e
    else:
        raise AssertionError("stand accepted an overrule")
print("  ok   status --json: another letter overrules; landing and stand refuse with the redo record")
doc.write_text(document("B", "  > **Applied.** Built on B.\n"))
git("commit", "-qam", "redone and recorded")
status("stood")
assert cli("landing", str(repo)).returncode == 0
print("  ok   status --json: the build record releases the overrule")
doc.write_text(document("B", "  > **Applied.** Built on B.\n" + owner_quote))
git("commit", "-qam", "an undated owner quote follows the build record")
status("overruled")
landing("overruled")
print("  ok   an undated final quote beginning with the owner's name invalidates the build record")
doc.write_text(document("Actually B"))
git("commit", "-qam", "prose in the box")
st = status("part-stood")
assert st["unanswered"] == 1 and st["standable"] == [] and st["unread"] == ["D1"], st
assert st["unstandable"] == [["D1", "answered since the stand, no listed option read"]], st
landing("unread answer")
print("  ok   status --json: prose is open and unstandable; landing refuses the unread answer")
doc.write_text(document("B", "  > **Applied.** Built on B.\n"))
git("commit", "-qam", "origin answer and its own build claim")
git("update-ref", "refs/remotes/origin/claude/overrule", "HEAD")
git("checkout", "-q", "--detach", "HEAD^")
git("branch", "-f", "claude/overrule", "HEAD")
git("checkout", "-q", "claude/overrule")
# Origin's B overrules the local prose hold. Local replies decide even if origin claims a build.
st = status("overruled")
assert "on origin; keel pull first" in st["reason"], st
doc.write_text(document())
git("commit", "-qam", "local empty box")
status("overruled")
git("update-ref", "-d", "refs/remotes/origin/claude/overrule")
status("stood")
print("  ok   status --json: origin ahead is judged against local records; the worse verdict wins")

local_tip = git("rev-parse", "HEAD")
for text, pick in ((document("as recommended").replace("➤ Recommended: " + A, "➤ Recommended: B"), "B"),
                   (document("as recommended").replace("  - C — nothing", "  - C — nothing\n  - D — another road")
                    .replace("➤ Recommended: " + A, "➤ Recommended: D"), "D"),
                   (document("as recommended", marked=True).replace("➤ Recommended: " + A, "➤ Recommended: B + C"), "B + C")):
    doc.write_text(text)
    git("commit", "-qam", "origin changes the recommendation and accepts it")
    git("update-ref", "refs/remotes/origin/claude/overrule", "HEAD")
    git("checkout", "-q", "--detach", local_tip)
    git("branch", "-f", "claude/overrule", local_tip)
    git("checkout", "-q", "claude/overrule")
    st = status("overruled")
    assert "stood on A, the box picks %s —" % pick in st["reason"], st
    landing("overruled")
git("update-ref", "-d", "refs/remotes/origin/claude/overrule")
status("stood")
print("  ok   origin's alias uses origin's recommendation, option letters and Pick: any metadata, with local records")

# queue-root-cause S3: keel landing judges the step's own transitive `after:` D-items, not every D of the doc
step_doc = repo / "docs/plan.md"
step_doc.write_text(
    "# Plan — design\n\n"
    "Status: answered — 2 of 2 decisions answered · action plan: 0 of 6 steps done\n\n"
    "- **D1 — First choice**\n"
    "  - A — keep\n"
    "  - B — drop\n\n"
    "  Reversible: yes\n\n"
    "  ➤ Recommended: A\n\n"
    "  ➤ Answer:\n"
    "  A\n"
    "  > **Applied.** Stood 2026-12-01: no objection by 2026-12-01 10:05 PST — A\n\n"
    "- **D2 — Second choice**\n"
    "  - A — keep\n"
    "  - B — drop\n\n"
    "  Reversible: yes\n\n"
    "  ➤ Recommended: A\n\n"
    "  ➤ Answer:\n"
    "  B\n"
    "  > **Applied.** Stood 2026-12-01: no objection by 2026-12-01 10:05 PST — A\n\n"
    "## Action plan\n\n"
    "- **S1 — Independent of D2** · session · after: D1 · status: done 2026-12-16 claude/step-scope\n"
    "- **S2 — Depends on D2** · session · after: D2 · status: done 2026-12-16 claude/step-scope\n"
    "- **S3 — Transitive on D2** · session · after: S2 · status: done 2026-12-16 claude/step-scope\n"
    "- **S4 — No D deps** · session · after: — · status: done 2026-12-16 claude/step-scope\n"
    "- **S5 — Worded D2** · session · after: `D2` (answered B) · status: done 2026-12-16 claude/step-scope\n"
    "- **S6 — Unread token** · session · after: once the owner's D2 stood · status: done 2026-12-16 claude/step-scope\n"
)
git("add", "docs/plan.md")
git("commit", "-qm", "stood plan with D2 overruled", "-m", "Stood-By: autofinish")
git("checkout", "-q", "-b", "claude/step-scope", "main")
git("checkout", "-q", "claude/overrule", "--", "docs/plan.md")
git("commit", "-qm", "carry stood plan", "-m", "Stood-By: autofinish")
brief = repo / "docs/handoff/2026-12-16-step-scope.md"
brief.parent.mkdir(parents=True, exist_ok=True)
for sid, want_rc in (("S1", 0), ("S4", 0), ("S2", 1), ("S3", 1), ("S5", 1), ("S6", 1)):
    brief.write_text("# step\nSteps: %s of docs/plan.md\n" % sid)
    git("add", "docs/handoff/2026-12-16-step-scope.md")
    git("commit", "-qm", "brief for " + sid)
    r = cli("landing", str(repo))
    assert r.returncode == want_rc, (sid, want_rc, r.returncode, r.stdout, r.stderr)
    if want_rc == 1:
        assert any(l.startswith("overruled: docs/plan.md — D2") for l in r.stdout.splitlines()), (sid, r.stdout)
# unnormalized brief path failing lookup fails closed even beside a valid canonical brief
brief.write_text("# step\nSteps: S1 of docs/plan.md\n")
brief2 = repo / "docs/handoff/2026-12-16-step-scope-extra.md"
brief2.write_text("# extra\nSteps: S99 of ./docs/plan.md\n")
git("add", "docs/handoff/2026-12-16-step-scope.md", "docs/handoff/2026-12-16-step-scope-extra.md")
git("commit", "-qm", "unnormalized missing step")
r = cli("landing", str(repo))
assert r.returncode == 1 and any(l.startswith("overruled: docs/plan.md — D2") for l in r.stdout.splitlines()), r.stdout
# cross-doc `<slug> S<n>` in a nested set carries transitive D-items
(repo / "docs/demo-2026-12-01.md").write_text(
    "# Demo\n\nStatus: building — 1 of 1 answered\n\nSee [shape](demo-shape-2026-12-01.md).\n\n"
    "## Action plan\n\n- **S1 — Build** · session · after: shape S2 · status: done\n"
)
(repo / "docs/demo-shape-2026-12-01.md").write_text(
    "# Shape\n\nStatus: building — 1 of 1 answered\n\nPart of [demo](demo-2026-12-01.md).\n\n"
    "## Action plan\n\n- **S2 — Shape step** · session · after: D2 · status: done\n"
)
own, complete = k._step_after_items(repo, repo / "docs/demo-2026-12-01.md", ["S1"])
assert complete is True and own.get("docs/demo-shape-2026-12-01.md") == {"D2"}, (own, complete)
# a second id in one token fails closed; words after the one id do not
for after, want in (("D1 and D2", False), ("D1 + D2", False), ("S2–S4", False), ("D1 (answered A)", True), ("D1 + 7 days", True)):
    p = repo / "docs/demo-2026-12-01.md"
    p.write_text("# Demo\n\nStatus: building — 1 of 1 answered\n\n## Action plan\n\n- **S1 — Build** · session · after: %s · status: done\n" % after)
    own, complete = k._step_after_items(repo, p, ["S1"])
    assert complete is want and (own == {"docs/demo-2026-12-01.md": {"D1"}} if want else own == {}), (after, own, complete)
# nested-set fail-closed: a broken cross-doc step in one brief clears scoping for sibling docs narrowed by another brief
git("checkout", "-q", "-b", "claude/set-failclosed", "main")
(repo / "docs/demo-2026-12-01.md").write_text(
    "# Demo\n\nStatus: building — 1 of 1 answered\n\nSee [shape](demo-shape-2026-12-01.md).\n\n"
    "## Action plan\n\n- **S1 — Build** · session · after: shape S99 · status: done 2026-12-16 claude/set-failclosed\n"
)
(repo / "docs/demo-shape-2026-12-01.md").write_text(
    "# Shape\n\nStatus: answered — 2 of 2 decisions answered · action plan: 1 of 1 steps done\n\n"
    "Part of [demo](demo-2026-12-01.md).\n\n"
    "- **D2 — Agreed**\n  - A — keep\n  - B — drop\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n  A\n"
    "  > **Applied.** Stood 2026-12-01: no objection by 2026-12-01 10:05 PST — A\n\n"
    "- **D3 — Overruled**\n  - A — keep\n  - B — drop\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n  B\n"
    "  > **Applied.** Stood 2026-12-01: no objection by 2026-12-01 10:05 PST — A\n\n"
    "## Action plan\n\n- **S2 — Shape step** · session · after: D2 · status: done 2026-12-16 claude/set-failclosed\n"
)
(repo / "docs/handoff").mkdir(parents=True, exist_ok=True)
(repo / "docs/handoff/2026-12-16-set-a.md").write_text("# a\nSteps: S1 of docs/demo-2026-12-01.md\n")
(repo / "docs/handoff/2026-12-16-set-b.md").write_text("# b\nSteps: S2 of docs/demo-shape-2026-12-01.md\n")
git("add", "docs/demo-2026-12-01.md", "docs/demo-shape-2026-12-01.md",
    "docs/handoff/2026-12-16-set-a.md", "docs/handoff/2026-12-16-set-b.md")
git("commit", "-qm", "nested set with broken cross-doc after and overruled sibling D3", "-m", "Stood-By: autofinish")
r = cli("landing", str(repo))
assert r.returncode == 1 and any(l.startswith("overruled: docs/demo-shape-2026-12-01.md — D3") for l in r.stdout.splitlines()), (r.returncode, r.stdout)
print("  ok   keel landing scopes overruled answers to the step's own transitive after: D-items (including sets and normalized paths, failing closed across sets)")

