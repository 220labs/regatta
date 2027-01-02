#!/usr/bin/env bash
# Pure hand-over judgments on a scratch repo and HOME. No launcher, network or live state.
set -u
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS DISPATCH_BRIEF
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
. "$B/../tests/config_fixture.sh"; WHARF_RUNS_CACHED_START=off; fixture_config "$T/config"   # it starts no tool by path, and fills no cache beside the source
# compiled code is kept under $T, never beside the source: facts() loads keel and build-review anew at each call, and
# compiling them each time was most of this file's four minutes
unset PYTHONDONTWRITEBYTECODE
export HOME="$T/home" PYTHONPYCACHEPREFIX="$T/pyc"
mkdir -p "$HOME"
python3 - "$B" "$T" <<'PY'
import importlib.machinery, json, os, subprocess, sys, types
from pathlib import Path
sys.path.insert(0, sys.argv[1])
sys.path.insert(0, str(Path(sys.argv[1]).parent / "lib"))
import core_path
core_path.require()
import common, handover as h

k = h.keel_module()
top = Path(sys.argv[2]) / "repo"
top.mkdir()
def git(*args):
    return h.git(top, *args)
git("init", "-q", "-b", "main")
git("config", "user.name", "test")
git("config", "user.email", "t@t")
(top / "file").write_text("base\n")
(top / "docs").mkdir()
(top / "docs/product.md").write_text("# Product — design\n\n- **D1 — Launch it.**\n"
                                    "  Reversible: yes\n  ➤ Recommended: A\n  ➤ Answer:\n")
git("add", ".")
git("commit", "-qm", "base")
git("update-ref", "refs/remotes/origin/main", "main")
branch = "claude/buildbox/2026-10-02-sample-s5"
git("checkout", "-qb", branch)
(top / "docs/handoff").mkdir(parents=True)
brief = top / "docs/handoff/2026-10-02-sample-s5.md"
brief.write_text("Task: build it\nSteps: S3 of docs/course.md\n")
doc = top / "docs/digest.md"
def digest(title="Land sample S5 (A land now / B hold)"):
    return ("# Sample — build digest\n\nWritten by `sr-worker`\n\n"
            "- **D1 — " + title + ".**\n  - A — land\n  - B — hold\n"
            "  Reversible: yes\n  ➤ Recommended: A\n  ➤ Answer:\n")
def commit():
    git("add", ".")
    git("commit", "-qm", "build", "--allow-empty")
def facts():
    return h.facts(top, branch, "main", k, session="build-session")
def judge(reply):
    return h.judge(reply, facts(), common.ending)

# Execute dispatch's actual classifier and build-proof reader on both supervisor roads.
scratch = top.parent
state = scratch / "build-end.json"
queue_rows = scratch / "build-queue.json"
queue = scratch / "build-queue"
queue_repo = scratch / "main-checkout"   # queue identity is the primary checkout, never the branch's worktree
queue.write_text("#!/usr/bin/env python3\nfrom pathlib import Path\nprint(Path(" + repr(str(queue_rows)) + ").read_text())\n")
queue.chmod(0o755)
dispatch = (Path(sys.argv[1]) / "dispatch").read_text()
functions = dispatch[dispatch.index("_head_origin_tip() {"):dispatch.index("queue_ended() {")]
end_script = scratch / "build-end.sh"
end_script.write_text(functions + '\nstate=$1; wt=$2; branch=$3; core=$4; here=$5; Q=$6; repo=$8; '
                      'sid=build-session; rc=${9:-0}; p_review=${10:-}; handed=${11:-0}; p_keel=""; dforge=none\n'
                      '_classify_build_end "$7"\n'
                      'tip_on=$(_head_origin_tip); tip="${tip_on%% *}"; on="${tip_on##* }"\n'
                      'if [ "$on" = 1 ] && [ -n "$tip" ]; then '
                      '  [ "$(_judge_build_proof "$tip")" = ok ] && echo "$tip 1" || echo "$tip 0"; '
                      'else echo "$tip_on"; fi\n')
transcript = Path.home() / ".claude/projects/build-end/build-session.jsonl"
transcript.parent.mkdir(parents=True)

def build_end(reply, road, queued=False, *, record=None, exit_code=0, review=False, api_error=False, handed=False, **entry):
    st = {"session": "build-session", "mode": "headless" if road == "headless" else "rc",
          "closing": common.ending(reply)[0], "end_reason": "idle 11 min"}
    st.update(record or {})
    state.write_text(json.dumps(st))
    transcript.write_text(json.dumps({"type": "assistant", "isApiErrorMessage": api_error, "message": {
        "model": "opus", "content": [{"type": "text", "text": reply}]}}, separators=(",", ":")) + "\n")
    row = dict({"repo": str(queue_repo), "branch": branch, "state": "running", "session": "build-session",
                "next": {"by": "build-session", "args": ["--note", "next step"]}}, **entry)
    queue_rows.write_text(json.dumps({"entries": [row] if queued else [], "unreadable": False}))
    result = subprocess.run(["bash", str(end_script), str(state), str(top), branch, str(Path(common.__file__).parent),
                             str(Path(sys.argv[1]).parent), str(queue), road, str(queue_repo), str(exit_code),
                             str(Path(sys.argv[1]) / "build-review") if review else "", "1" if handed else "0"],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    return lines[0].split("\x1f")[:4], lines[1].split()[-1]

ask_file = Path(git("rev-parse", "--absolute-git-dir")) / "claude/ask.json"
def relay_record(rel, title, **fields):
    return dict({"rel": rel, "doc": str(top / rel), "item": "D1", "title": title,
                 "branch": branch, "session": "build-session", "verdict": "delivered", "answered": None}, **fields)
def record_relays(*rows):
    ask_file.parent.mkdir(parents=True, exist_ok=True)
    ask_file.write_text(json.dumps({"asks": rows}))
checks = 0
def check(value, label):
    global checks
    assert value, label
    checks += 1
    print("  ok   " + label)

# Exercise the real review gate on a recorded, unended round and an explicit cap, combined with failures.
review_file = Path(git("rev-parse", "--absolute-git-dir")) / "claude/build-review.json"
review_file.parent.mkdir(parents=True, exist_ok=True)
for capped in (False, True):
    loop = {"session": "build-session", "branch": branch, "rounds": [{}]}
    if capped:
        loop.update(ended=1, outcome="cap")
    review_file.write_text(json.dumps(loop))
    for road in ("headless", "rc"):
        for reason, exit_code, api_error, expected in (
                ("API error: unavailable", 0, False, ["failed", "arm", "api-error", "0"]),
                ("usage limit reached", 0, False, ["failed", "arm", "usage-limit", "0"]),
                ("idle 11 min", 0, True, ["failed", "arm", "api-error", "0"]),
                ("claude exited", 137, False, ["failed", "host", "exit-137", "0"]),
                ("idle 11 min", 0, False, ["failed", "unfinished", "review-held", "1"])):
            got, _ = build_end("Built.", road, record={"end_reason": reason}, exit_code=exit_code,
                               review=True, api_error=api_error)
            check(got == (["failed", "unfinished", "cap-review", "1"] if capped else expected),
                  "build end keeps explicit cause with interrupted review, preserves cap: %s/%s/%s/%s"
                  % (road, capped, reason, exit_code))
review_file.unlink()

doc.write_text(digest()); commit()
wait = "🛑 " + common.WAITING_PREFIX + "D1 of docs/digest.md"
check(not judge(wait), "landing-only D1 ending on WAITING hands over")
# S4's landing review: a handed build's landing-only WAITING line is the hand-over its finish answers, judged as
# yolo_judge judges it; any other build's WAITING line still parks
for road in ("headless", "rc"):
    got, _ = build_end(wait, road, handed=True)
    check(got[0] == "clean", "a handed build's landing-only WAITING end is judged clean on the %s road (%s)" % (road, got))
    got, _ = build_end(wait, road)
    check(got[:3] == ["failed", "unfinished", "waiting"], "  an unhanded one still parks waiting (%s)" % (got,))
# a person's `dispatch --end` is a stop, never a host failure another host reruns
for road, code in (("headless", 143), ("rc", 0)):
    got, _ = build_end("Working.", road, record={"end_reason": "ended by dispatch --end (was busy)"}, exit_code=code)
    check(got[0] == "stopped", "a person's dispatch --end reads as a stop on the %s road (%s)" % (road, got))
# a warm run autofinish ended for its landing (dispatch-rc's end_warm) is a stop too, never a counted failure
got, _ = build_end("Done.", "rc", record={"end_reason": "ended for its landing (autofinish; D2 of dispatch-warm-hour)"}, exit_code=0)
check(got[0] == "stopped", "a warm run ended for its landing reads as a stop (%s)" % (got,))
check(not judge("RELAYED TO run-7 — docs/digest.md D1"), "legacy landing relay hands over")
check(bool(judge("RELAYED TO run-7 — docs/other.md D1")), "a different relayed question still holds")
check(bool(judge("RELAYED TO run-7 — D1 of docs/other.md (landing status: docs/digest.md)")),
      "mentioning a landing doc does not clear another doc's unanswered relay")
check(bool(judge("RELAYED TO run-7 — D1 of other-docs/digest.md")), "a doc path substring never clears another relay")
check(not judge("RELAYED TO run-7 — D1 of " + str(doc)), "an absolute link to this build's landing item hands over")
check(bool(judge("RELAYED TO run-7 — the deployment question")), "an unlinked relay still holds")
for extra in ("🛑 " + common.WAITING_PREFIX + "D1 of docs/digest.md, and rotate the staging deploy key before it lands",
              "RELAYED TO run-7 — docs/digest.md D1; also: which region should the bucket live in?",
              "🛑 " + common.WAITING_PREFIX + "D1 of docs/digest.md, and paste the deploy token into the vault"):
    check("says more" in judge(extra), "a real ask beside the landing ref holds: " + extra[-40:])
check(not judge("🛑 " + common.WAITING_PREFIX + "D1 of docs/digest.md."), "trailing punctuation alone is no second ask")
title = "Land sample S5 (A land now / B hold)."
check(not judge("🛑 " + common.WAITING_PREFIX + "D1 in docs/digest.md (" + title[:60] + ")"), "bin/ask's own WAITING line for the landing item hands over")
check(bool(judge("RELAYED TO skipper-1 — D1, " + title[:60])), "a title-only relay without its ask record holds")
record_relays(relay_record("docs/digest.md", title))
check(not judge("RELAYED TO skipper-1 — D1, " + title[:60]), "bin/ask's recorded RELAYED landing item hands over")
check(bool(judge("RELAYED TO skipper-1 — D1, Choose the storage backend")), "a relay line naming another title holds")
doc.write_text(digest("Launch it")); commit()
relay = "RELAYED TO skipper-1 — D1, Launch it."
record_relays(relay_record("docs/product.md", "Launch it."))
check(bool(judge(relay)), "a recorded unchanged product question holds beside a landing D1 with the same title")
record_relays(relay_record("docs/digest.md", "Launch it."))
check(not judge(relay), "the recorded doc and item identify the obsolete landing question")
record_relays(relay_record("docs/digest.md", "Launch it."), relay_record("docs/product.md", "Launch it."))
check(bool(judge(relay)), "two recorded questions with the same displayed item and title are ambiguous and hold")
for fields in ({"session": "another-session"}, {"branch": "claude/buildbox/other"}, {"item": "D2"},
               {"answered": 1}, {"verdict": "unreachable"}):
    record_relays(relay_record("docs/digest.md", "Launch it.", **fields))
    check(bool(judge(relay)), "an unrelated or ended relay record holds: " + str(fields))
# a question this run relayed and nobody answered holds on any ending, its doc unchanged by the branch
# (the landing review's S2-1, pick A: this run's session only)
design = relay_record("docs/design.md", "Choose the storage backend", item="D3")
for fields in ({}, {"verdict": "unreachable"}, {"verdict": "none"}):
    record_relays(dict(design, **fields))
    for reply in (common.HANDOVER_LINE, "✅ " + common.IDLE_PREFIX + "built", "Built."):
        check("docs/design.md D3" in judge(reply), "an unanswered relay holds: %s, ending %s" % (fields or "delivered", reply[-20:]))
for fields in ({"session": "another-session"}, {"answered": 1}, {"verdict": "dry-run"}):
    record_relays(dict(design, **fields))
    check(not judge(common.HANDOVER_LINE), "another session's, an answered or a dry-run relay is no hold: " + str(fields))
record_relays(relay_record("docs/digest.md", "Launch it."))
check(not judge(common.HANDOVER_LINE), "an unanswered relay of the obsolete landing item itself is no hold")
ask_file.write_text("{")
check(bool(judge(relay)), "an unreadable relay record holds")
doc.write_text(digest()); commit()
check("Do-this-now" in judge("Built.\n\n## Do this now\n\n```\nsecrets set DEPLOY_TOKEN\n```\n"), "a Do-this-now block holds, no closing line needed")
check("moved its work" in judge(common.ADDRESS + "THIS SESSION MOVED TO laptop — CLOSE THIS TAB. THE WORK CONTINUES THERE."),
      "a run that moved its work elsewhere holds")
check(not judge(common.FINISH_LINES[0]), "a finish done line still hands over")
check("note for the owner" in judge("Built. Rotate the deploy key by hand first.\n\n✅ " + common.FINISH_LINES[1]),
      "the finish line that leaves a note for the owner holds")
doc.write_text(digest().replace("  ➤ Answer:\n", "  ➤ Answer: B — hold until the vendor's quota is raised\n")); commit()
check("answered" in judge(common.IDLE_PREFIX + "held per D1"), "a landing item the owner answered hold holds")
doc.write_text(digest().replace("  ➤ Answer:\n", "  ➤ Answer: A\n")); commit()
check(not judge(common.HANDOVER_LINE), "a landing item the owner answered land hands over")
# a landing question keel's stand closed keeps the landing road (finish removes it), never "open for the owner"
doc.write_text(digest() + "  > **Applied.** Stood 2026-12-06: no objection by 2026-12-06 09:14 PST — A\n"); git("add", ".")
git("commit", "-qm", "Keel: stand\n\nStood-By: autofinish")
f = facts()
check("docs/digest.md D1" in f.get("landing", []) and not any(e.startswith("docs/digest.md D1") for e in f.get("open", [])),
      "a stood landing question stays on the landing road: " + repr(f))
for answer, option in (("B", "postpone the landing"), ("B", "never land this branch; abandon it"), ("Never land it", "hold"),
                       ("A, but rotate the deploy key first", "hold")):
    doc.write_text(digest().replace("  - B — hold\n", "  - B — " + option + "\n").replace("  ➤ Answer:\n", "  ➤ Answer: " + answer + "\n")); commit()
    check("answered" in judge(common.HANDOVER_LINE), "an owner's answer that is no plain land holds: " + answer + " / " + option)
doc.write_text(digest()); commit()
check(bool(judge("⚠ build incomplete\n" + common.HANDOVER_LINE)), "a warning still holds")
check(not judge("✅ " + common.IDLE_PREFIX + "built and checked"), "idle complete build hands over")
check(not judge("Built and checked."), "a completed reply need not carry a magic hand-over line")
doc.write_text(digest().replace("# Sample — build digest", "# Sample").replace("Written by `sr-worker`", "")); commit()
check(not judge(wait), "an explicit own-branch landing title works without a digest heading")
doc.write_text(digest("Launch it").replace("# Sample — build digest", "# Product — design").replace("Written by `sr-worker`", "")); commit()
check(bool(judge(wait)), "a product design's implicit launch question is a real ask")
doc.write_text(digest()); commit()
check(any("landing this build" in e for e in k.lint(doc.read_text(), path=doc)[0]), "keel lint refuses a landing D-item in a build digest")
r = subprocess.run([str(Path(k.__file__)), "lint", str(doc)], capture_output=True, text=True)
check(r.returncode == 1 and "landing this build" in r.stdout, "keel lint CLI enforces the error")
for title in ("Land this branch", "Launch it", "Finish this run", "Merge sample S5", "Should we land sample-s5"):
    check(k.landing_subject(title, branch), "own-branch subject: " + title)
for title in ("Launch the product", "Land other-branch", "Finish the migration", "Land sample S5 after buying credits", "Landing page layout"):
    check(not k.landing_subject(title, branch), "real decision retained: " + title)
check(not any("landing this build" in e for e in k.lint(digest().replace("# Sample — build digest", "# Sample — design").replace("Written by `sr-worker`", "Written by `architect`"))[0]), "attended design is unaffected")
doc.write_text(digest("Choose the storage backend")); commit()
check(bool(judge(common.HANDOVER_LINE)), "non-landing D-item holds even on the hand-over line")
check(bool(judge(wait)), "non-landing D-item holds on WAITING")
doc.write_text("# Sample — build digest\nImplementation and check done.\n"); commit()
pending = common.PENDING_PREFIX + "keel step docs/course.md S3 done --stamp — doc not on main"
check(not judge(pending), "stamp-only ending hands over with a doc absent from this branch")
queued = common.PENDING_PREFIX + "queued " + branch + " (normal); the next step waits for a run to end; the skipper finishes it"
for road in ("headless", "rc"):
    check(build_end(pending, road) == (["clean", "", "", "0"], "1"),
          road + ": a judged stamp-only pending ending completes its build")
    check(build_end(queued, road, queued=True) == (["clean", "", "", "0"], "1"),
          road + ": the prescribed pending ending completes a recorded continuation")
    for fields in ({}, {"session": "another-run"}, {"branch": branch + "-other"}, {"next": None}):
        check(build_end(queued, road, queued=bool(fields), **fields) == (["failed", "unfinished", "waiting", "1"], "0"),
              road + ": an unrecorded or foreign continuation stays parked: " + str(fields))
    check(build_end(common.PENDING_PREFIX + "the integration check", road, queued=True)
          == (["failed", "unfinished", "waiting", "1"], "0"), road + ": a continuation clears no other pending work")
check(not judge(common.PENDING_PREFIX + "keel step docs/course.md S3 done --branch " + branch + " --stamp"),
      "the stamp command's branch flag is supported")
check(not h.stamp_only(common.PENDING_PREFIX + "stamp S9 in docs/course.md",
                       ["docs/course.md S3 — pending", "docs/other.md S9 — pending"]),
      "a doc and step must match as a pair, never across two owed stamps")
for payload in ("the reviewers, then stamp", "the integration check", "keel step docs/other.md S3 done --stamp", "stamp S9"):
    check(bool(judge(common.PENDING_PREFIX + payload)), "real or mismatched pending work holds: " + payload)
note = h.finish_note(top, branch, "main", k)
check("Stamp owed: docs/course.md S3" in note and "PR body" in note, "finish prompt names the owed stamp in its PR")
course = top / "docs/course.md"
course.write_text("# Course\n\n## Action plan\n\n- **S3 — Build it** · session · status: wip\n")
commit()
unwritable = common.PENDING_PREFIX + "stamp S3 in docs/course.md — could not write the stamp"
check(not judge(unwritable), "an unwritable step stamp the closing line names exactly hands over")
for road in ("headless", "rc"):
    check(build_end(unwritable, road) == (["clean", "", "", "0"], "1"),
          road + ": the supported wip stamp exception completes its build")
    check(build_end(queued, road, queued=True) == (["failed", "unfinished", "waiting", "1"], "0"),
          road + ": a recorded continuation clears no open step")
check(not judge(common.PENDING_PREFIX + "Stamp owed: docs/course.md S3"), "the prompt's own Stamp owed line hands over")
check(not judge(common.PENDING_PREFIX + "Stamp owed: docs/course.md S3."), "  and with a closing period (named() cuts it as stamp_only does)")
for path in (str(course), "./docs/course.md", str(top / "docs/../docs/course.md")):
    for payload in ("Stamp owed: %s S3", "keel step %s S3 done --stamp", "stamp S3 in %s"):
        check(not judge(common.PENDING_PREFIX + payload % path), "a normalized stamp path hands over: " + payload % path)
for path in (str(top.parent / "elsewhere/docs/course.md"), "../elsewhere/docs/course.md", "other-docs/course.md"):
    check(bool(judge(common.PENDING_PREFIX + "Stamp owed: %s S3" % path)), "a different document with the same suffix holds: " + path)
check(bool(judge(common.PENDING_PREFIX + "Stamp owed: docs/course.md S3, then the review")), "a Stamp owed line with more work holds")
check(bool(judge("⏳ " + common.LANDER_PREFIX + "fix round 1 of 3")), "a lander line holds: its next move is the lander's, never a launch beside it (S7)")
check(bool(judge(common.HANDOVER_LINE)), "a wip step on this branch holds on the hand-over line")
check(bool(judge(common.PENDING_PREFIX + "stamp S3")), "a stamp wait that names no doc waives no step on this branch")
check("Stamp owed" not in h.finish_note(top, branch, "main", k) and "Still open" in h.finish_note(top, branch, "main", k),
      "without the judge's waiver the finish waives no step whose doc is on this branch")
check("Stamp owed: docs/course.md S3" in h.finish_note(top, branch, "main", k, owed="docs/course.md S3\n"),
      "the judge's waived pair reaches the finish's note")
brief.write_text("Task: build it\nSteps: S3, S4 of docs/course.md\n")
course.write_text("# Course\n\n## Action plan\n\n- **S3 — Build it** · session · status: wip\n- **S4 — Then this** · session · status: not started\n")
commit()
held = judge(unwritable)
check("S4" in held and "not started" in held, "a not-started step holds beside a stamp the line waives")
check(bool(judge(common.HANDOVER_LINE)), "a not-started step holds on the hand-over line")
check("not started" in judge(common.PENDING_PREFIX + "keel step docs/course.md S4 done --stamp"),
      "a not-started step holds even when the closing line names it")
check("docs/course.md S4" not in h.finish_note(top, branch, "main", k, owed="docs/course.md S3\ndocs/course.md S4\n").split("Still open")[0],
      "a not-started step the judge never waived stays out of the finish's waiver")
brief.write_text("Task: build it\nSteps: S7 of docs/course.md\n"); commit()
check("no such step" in judge(common.PENDING_PREFIX + "keel step docs/course.md S7 done --stamp"), "a no-such-step holds even when the line names it")
check(bool(judge(common.HANDOVER_LINE)), "a no-such-step holds on the hand-over line")
check("Stamp owed" not in h.finish_note(top, branch, "main", k, owed="docs/course.md S7\n"), "the finish never waives a no-such-step")
course.write_text("# Course\n\n## Action plan\n\n- **S3 — Build it** · session · status: deferred\n"); commit()
brief.write_text("Task: build it\nSteps: S3 of docs/course.md\n"); commit()
check("deferred" in judge(common.PENDING_PREFIX + "Stamp owed: docs/course.md S3"), "a step keel reads as not started holds even when named")
brief.write_text("Task: build it\nSteps: S3 of docs/course.md.\n"); commit()
check("does not read as its Course doc" in judge(common.HANDOVER_LINE), "a Steps line whose doc is on this branch, misspelt, holds")
course.write_text("# Course\n\n## Action plan\n\n- **S3 — Build it** · session · status: wip\n")
brief.write_text("Task: build it\nSteps: S2 of docs/my+notes.md\n"); commit()
check(bool(judge(common.HANDOVER_LINE)), "a Steps doc no queued finish could carry holds on both roads")
brief.write_text("Task: build it\n"); commit()
check(not judge(common.PENDING_PREFIX + "Stamp owed: docs/course.md S3"), "a Stamp owed line with nothing owed hands over")
brief.write_text("Task: build it\nSteps: S2 of docs/elsewhere.md\n"); commit()
check(not judge(common.HANDOVER_LINE), "a stamp in a doc not on this branch is waived on the hand-over line")
check("Stamp owed: docs/elsewhere.md S2 — the doc is not on this branch" in h.finish_note(top, branch, "main", k),
      "the finish names a doc-not-on-branch stamp as owed")
# keel-requirements S6 (D2-B): a done step that names a must `not met:` holds, as G4's `keel landing` refuses it
def cut_course(pri):
    course.write_text("# Course\n\n## Requirements\n\n- **R1 · %s** — the one it needs\n\n## Action plan\n\n"
                      "- **S3 — Build it** · session · meets: R1 · status: done 2026-11-24 %s\n"
                      "  - not met: R1 — out of time\n" % (pri, branch))
cut_course("must")
brief.write_text("Task: build it\nSteps: S3 of docs/course.md\n"); commit()
held = judge(common.HANDOVER_LINE)
check("a must, not met" in held and "out of time" in held, "a done step naming a must not met holds the hand-over")
check("park it" in h.next_action("its brief names open steps: docs/course.md S3 — done, but names R1, a must, not met — out of time"),
      "  and its next action says build the must or park the step, never mark it done")
check(bool(judge(common.PENDING_PREFIX + "Stamp owed: docs/course.md S3")), "  and no stamp line waives it")
cut_course("should"); commit()
check(not judge(common.HANDOVER_LINE), "a done step naming a should not met hands over")
course.write_text("# Course\n\n## Action plan\n\n- **S3 — Build it** · session · status: wip\n")
brief.write_text("Task: build it\nSteps: S2 of docs/elsewhere.md\n"); commit()
check("mark it done" in h.next_action("its brief names open steps: docs/course.md S4 — not started"), "an open step names what makes it land")
brief.write_text("Task: build it\nSteps: S3 of docs/course.md\n")
doc.write_text(digest()); commit()
check("remove these obsolete landing questions" in h.finish_note(top, branch, "main", k), "finish removes obsolete landing asks without fabricating answers")
af = importlib.machinery.SourceFileLoader("handover_af", str(Path(sys.argv[1]) / "autofinish-run")).load_module()
target = types.SimpleNamespace(branch=branch, path=str(top), primary=str(top), window="finish-demo")
os.environ["HANDOVER_OWED"] = "docs/course.md S3\n"
prompt = af.start_cmd(target, "finish-fixture", by="handed")[2]
check(prompt.split("\n\n", 1)[0] == "/finish %s --unattended" % branch,
      "the handed prompt's command has no hold or mode flag before its multiline note")
check("Stamp owed: docs/course.md S3" in prompt and "remove these obsolete landing questions" in prompt,
      "the actual handed launcher carries both obligations into its finish prompt")
del os.environ["HANDOVER_OWED"]
prompt = af.start_cmd(target, "finish-fixture", by="handed")[2]
check("Stamp owed" not in prompt and "Still open" in prompt, "the launcher with no waiver from dispatch holds the open step")
# a relaunch of a handed landing (a chain after a review stop, a lander after a login or limit stop) has no env of the
# judge's: it reads the stop it continues, which recorded the note and the waiver (the re-landing's review, 2026-11-06)
stop = {"by": "handed", "handover": True, "owed": ["docs/course.md S3"]}
check(af.handover_of("handed", "chain", stop) == (True, ["docs/course.md S3"]), "a chain relaunch of a handed run keeps its waiver")
check(af.handover_of("lander", "lander", stop) == (True, ["docs/course.md S3"]), "a lander start on a handed stop keeps it too")
check(af.handover_of("lander", "chain", {"by": "lander", "handover": True, "owed": ["docs/course.md S3"]})[0],
      "  and a chain relaunch of that lander run, a second hop")
check(af.handover_of("lander", "lander", {"by": "handed"}) == (True, []), "a handed stop with nothing waived still carries the note")
check(af.handover_of("lander", "lander", {"by": "sweep"}) == (False, []), "a lander start on any other stop carries none")
check(af.handover_of("sweep", "sweep", stop) == (False, []), "a sweep's start carries none")
target.handover = af.handover_of("lander", "lander", stop)
prompt = af.start_cmd(target, "finish-fixture", by="lander")[2]
check("Stamp owed: docs/course.md S3" in prompt and "remove these obsolete landing questions" in prompt,
      "the lander relaunch's finish prompt carries the hand-over's note and waiver")
del target.handover
dq = importlib.machinery.SourceFileLoader("handover_dq", str(Path(sys.argv[1]) / "dispatch-queue")).load_module()
entry = lambda **f: {"tip": "a" * 40, "finish": dict({"by": "handed", "rule": "C", "merge": False, "hold": False}, **f)}
check(dq.finish_bad(entry(owed=["docs/course.md S3"])) is None, "a queued handed finish carries the stamps its judge waived")
check(dq.finish_bad(entry(by="lander", road="login", owed=["docs/course.md S3"])) is None,
      "a queued lander relaunch of a handed stop carries them too")
for bad, label in ((dict(by="sweep", owed=["docs/course.md S3"]), "another --by"), (dict(owed="docs/course.md S3"), "a string"),
                   (dict(owed=["docs/course.md S3; rm -rf"]), "a stray word")):
    check(dq.finish_bad(entry(**bad)), "the queue refuses owed stamps on " + label)
doc.write_bytes(b"\xff")
try:
    facts()
except UnicodeDecodeError:
    check(True, "unreadable changed doc fails closed")
else:
    check(False, "unreadable changed doc fails closed")
check("answer the named" in h.next_action("open for the owner: docs/digest.md D1"), "a held decision names what makes it land")
for why, want in (("refused twice, 60 s apart: 3 other runs are busy (cap 3) — the next step waits for a run to end", "run capacity"),
                  ("autofinish-run exit 5: not started: busy — the next step waits for a run to end", "run capacity"),
                  ("origin/main unreadable here", "fetch origin"),
                  ("the week's budget is unreadable (URLError: Network is unreachable)", "budget"),
                  ("its run record is unreadable (/logs/2026-11-05-network-fix.json)", "repair the named"),
                  ("/srv/wt/question-bank has uncommitted changes", "publish this build"),
                  ("a next step is queued on this branch, or the queue does not read (dispatch --queue)", "queued or scheduled"),
                  ("its brief names open steps: docs/course.md S7 — no such step in its Action plan", "exist in its Course doc")):
    check(want in h.next_action(why), "next action for: " + why[:50])
check("review loop" in h.next_action("its review loop ended cap"), "a review loop at its round cap names its findings, not capacity")
for why, want in (("its last reply stops for the owner: WAITING FOR YOU — D1 raise the cap on the export job", "answer the named"),
                  ("the mode is now default (plan.json): the sweep judges it under that mode's rules", "the mode the owner set"),
                  ("autofinish is disarmed on this Mac", "bin/autofinish arm")):
    check(want in h.next_action(why), "next action reads the cause alone: " + why[:40])
# an owner's D-item the doc held on main, in a doc this branch changes, is the owner's: it holds
git("checkout", "-q", "--", ".")   # the unreadable-doc case's bytes, never committed
git("checkout", "-q", "main")
owner = top / "docs/ci-design.md"
owner.parent.mkdir(exist_ok=True)
owner.write_text("# CI — design\n\nWritten by `architect`\n\n- **D2 — Ship the build (A on tag / B on every push).**\n"
                 "  - A — on tag\n  - B — on every push\n  Reversible: no\n  ➤ Recommended: A\n  ➤ Answer:\n")
git("add", "."); git("commit", "-qm", "owner doc")
git("checkout", "-q", branch); git("merge", "-q", "--no-edit", "main")
owner.write_text(owner.read_text().replace("Written by `architect`\n", "Written by `architect`\n\nA line the build added.\n")); commit()
check("docs/ci-design.md D2" in judge(common.HANDOVER_LINE), "an owner's open D-item from main stays open, never an obsolete landing ask")
# relay-letter (2026-11-24): a skipper's own take (helm's `ask answer --pick B`) on a Reversible: yes item this branch
# asked counts as answered (a Reversible: no one is kept the owner's by helm's ask, which never writes such a take)
asked = top / "docs/asked.md"
def asked_doc(rev, answer):
    return ("# Export — design\n\nWritten by `architect`\n\n- **D1 — Where the export job runs.**\n"
            "  - A — rent a cloud VM\n  - B — a cron job on the node\n\n  Reversible: " + rev + "\n\n"
            "  ➤ Recommended: B\n\n  ➤ Answer:\n  " + answer + "\n")
def opened(key):
    why = judge(common.HANDOVER_LINE)
    return why.startswith("open for the owner: ") and key in why
take = "Relayed from sk (skipper, 2026-11-24): B — session 7c5cda81"
asked.write_text(asked_doc("yes", take)); commit()
k_text, _, _ = k.mark_nopicks(asked.read_text()); asked.write_text(k_text); commit()   # intake reads the pick
check("docs/asked.md" not in judge(common.HANDOVER_LINE), "a skipper's --pick on a Reversible: yes item: answered, the landing goes on")
asked.write_text(asked_doc("yes", "Relayed from sk (skipper, 2026-11-24): B — taken by the skipper: the cron job is enough")); commit()
k_text, _, _ = k.mark_nopicks(asked.read_text()); asked.write_text(k_text); commit()
check(opened("docs/asked.md D1"), "a skipper's free text after its letter: reopened, the owner's")
asked.write_text(asked.read_text() + "\n  > **Revised.** went with B\n"); commit()
check(opened("docs/asked.md D1"), "  …and a builder's own reply under it releases nothing")
# a `keel choice` scaffold with a blank left holds the hand-over whatever its items read: a fresh one parses as no
# item, an answered one may keep a blank row (the finish review of ad-hoc-decisions S2; autofinish's
# `_open_d_items` holds it the same way). Under docs/ only: a CHANGELOG naming the token in prose is no decision.
asked.unlink(); owner.unlink(); commit()
pick = top / "docs/pick-2026-11-30.md"
pick.write_text("\n".join(k.scaffold("pick", date="2026-11-30")) + "\n"); commit()
check("docs/pick-2026-11-30.md (a scaffold blank)" in judge(common.HANDOVER_LINE), "a fresh keel choice scaffold holds the hand-over")
filled = pick.read_text().replace("<fill: D1 — what is decided>", "D1 — Where the label is cut")
filled = filled.replace("<fill: one line of context, what forces the choice>", "the chip overflows")
filled = filled.replace("➤ Answer:", "➤ Answer:\n  A")
pick.write_text(filled); commit()
check("(a scaffold blank)" in judge(common.HANDOVER_LINE), "  and one answered with a blank row left")
pick.unlink()
(top / "CHANGELOG.md").write_text("- a doc quoting <fill: x> in prose\n"); commit()
check("scaffold blank" not in (judge(common.HANDOVER_LINE) or ""), "  a blank outside docs/ holds nothing")
# a stood item (empty box, keel's `> **Applied.** Stood …` reply, written by a `Stood-By: autofinish` commit) reads
# answered as `keel status` counts it; an item with an empty box and no reply stays open (remedy-flip, 2026-12-21)
stand = top / "docs/stand.md"
stood_line = "  > **Applied.** Stood 2026-12-06: no objection by 2026-12-06 09:14 PST — B\n\n"
def stand_doc(one="", two="", rec="B", rev="yes"):
    item = ("- **D%d — Where the label is cut.**\n  - A — left\n  - B — right\n\n  Reversible: %s\n\n"
            "  ➤ Recommended: %s\n\n  ➤ Answer:\n\n")
    return "# Stand — design\n\nWritten by `architect`\n\n" + item % (1, "yes", rec) + one + item % (2, rev, "B") + two
def by_stand(text, path=stand):
    path.write_text(text); git("add", "."); git("commit", "-qm", "Keel: stand\n\nStood-By: autofinish")
def plain(text, path=stand):
    path.write_text(text); commit()
def is_open(item, rel="docs/stand.md"):
    return any(e.startswith(rel + " " + item) for e in facts()["open"])
def restart():
    stand.unlink(missing_ok=True); commit(); plain(stand_doc())
restart(); plain(stand_doc(stood_line))
check(is_open("D1"), "a stood reply with no stand commit on the doc stays open")
restart(); stand.write_text(stand_doc(stood_line)); git("add", ".")
git("commit", "-qm", "Docs: the judge reads the Stood-By: autofinish commit as the proof")
check(is_open("D1"), "  and a commit naming the trailer in prose is no stand commit")
restart(); by_stand(stand_doc(stood_line))
check(not is_open("D1") and is_open("D2"), "a stood item is answered; the item with no reply stays open: " + repr(facts()["open"]))
check("docs/stand.md D2" in judge(common.HANDOVER_LINE), "  and the judge names the one left open")
# the record is the item's last text: an objection or another pick's note below it holds, keel's own marks do not
for below in ("  no, take A instead\n\n", "  > no, take A instead\n\n", "  > **Revised.** went with A after the probe failed\n\n",
              "  > **Applied.** Built on A.\n\n", "  > **Reopened.** the stand missed a constraint\n\n"):
    plain(stand_doc(stood_line + below))
    check(is_open("D1"), "  text below the stand record leaves it open: " + below.strip())
plain(stand_doc(stood_line + "  > **Design pass.** checked\n\n"))
check(not is_open("D1"), "  and keel's own mark below it does not")
plain(stand_doc(stood_line, rec="B, and delete the archive"))
check(is_open("D1"), "  a recommendation reworded since the stand is open again")
# a bare letter names no option: what the stand closed is the item's whole text (the landing review, 2026-12-22)
for was, now in (("  - B — right\n", "  - B — delete the archive\n"), ("Where the label is cut", "Whether the archive goes"),
                 ("  ➤ Answer:\n", "  ➤ Answer:\n\n  > no, take A instead\n"),
                 ("  ➤ Answer:\n", "  ➤ Answer:\n\n  > **Revised.** went with A after the probe failed\n")):
    plain(stand_doc(stood_line).replace(was, now, 1))
    check(is_open("D1"), "  an item changed since its stand is open again: " + now.strip())
plain(stand_doc(stood_line))
check(not is_open("D1"), "  and the same text put back is answered")
# a trailer commit whose parent does not parse (D1 twice) is skipped, never raised, and hides no genuine stand
plain(stand_doc(stood_line) + stand_doc()); by_stand(stand_doc(stood_line))
check(not is_open("D1"), "  a trailer commit on an unparsable parent is passed over for the genuine stand")
# the stand commit proves only the record it wrote itself
plain(stand_doc(stood_line, stood_line))
check(not is_open("D1") and is_open("D2"), "  a line typed under another item later borrows no stand commit")
plain(stand_doc(stood_line, stood_line.replace("— B", "— A")))
check(is_open("D2"), "  nor does one naming another pick than the Recommended one")
plain(stand_doc(stood_line, "  > **Applied.** Stood up the label service on B\n\n"))
check(is_open("D2"), "  and a loose `Applied.` line is no stand record")
restart(); by_stand(stand_doc(stood_line, stood_line, rev="no"))
check(not is_open("D1") and is_open("D2"), "  a stand line under a Reversible: no item is open")
plain(stand_doc(stood_line, stood_line))
check(is_open("D2"), "  and stays open once the item is flipped to yes")
restart(); prose = stood_line.replace("— B", "— keep the old label")
plain(stand_doc(rec="keep the old label")); by_stand(stand_doc(prose, rec="keep the old label"))
check(not is_open("D1"), "a stood prose recommendation is answered")
plain(stand_doc(prose, rec="delete the archive"))
check(is_open("D1"), "  and one rewritten since is open")
# a doc's name is a path, never a pattern: `[s]tand.md` borrows nothing from stand.md's stand commit
restart(); by_stand(stand_doc(stood_line)); glob = top / "docs/[s]tand.md"; plain(stand_doc(stood_line), glob)
check(is_open("D1", "docs/[s]tand.md") and not is_open("D1"), "a glob-named doc borrows no stand commit")
glob.unlink(); commit()
# a preparation curates the stand's commit away: the trailer it carries over proves the item, on a host with no backup
# (its own title: the stands above are still in HEAD's history, and would prove the same text)
crate = lambda line: stand_doc(line).replace("the label", "the crate")
stand.unlink(missing_ok=True); commit(); plain(crate(""))
fork = git("rev-parse", "HEAD"); by_stand(crate(stood_line))
import landingready
name = git("symbolic-ref", "--short", "HEAD")
message = landingready.with_stands(top, name, fork, "Subject\n\nBody.\n\nCo-Authored-By: A\n")
check(message.count("Stood-Item: docs/stand.md#D1 ") == 1 and "#D2" not in message
      and message.rstrip().endswith("Co-Authored-By: A"), "one trailer, for the item that stood: " + message)
scan = Path(sys.argv[1]).parent.parent / "helloworld/bin/helloworld"
if scan.is_file():  # the publish gate's scan drops the line as the replay does: its hash is no commit sha to refuse
    hw = importlib.machinery.SourceFileLoader("handover_hw", str(scan)).load_module()
    check(hw.public_message(message) == ("Subject", "Body."), "the publish drops the trailer: %r" % (hw.public_message(message),))
git("reset", "-q", "--soft", fork); commit()
check(is_open("D1"), "a stand curated away without its trailer is open")
git("commit", "-q", "--amend", "-m", message)
check(not is_open("D1") and is_open("D2"), "  and answered with it, its sibling still open")
again = landingready.with_stands(top, name, fork, "Subject\n\nBody.\n\nCo-Authored-By: A\n")
check(again == message, "  a second preparation carries the same trailer")
plain(crate(stood_line).replace("A — left", "A — both"))
check(is_open("D1"), "  but an item rewritten since is open")
# the brief's own item: the preparation removes the brief, so its line is taken before that and carried by the next one
held = "docs/handoff/2026-12-20-held.md"
fork = git("rev-parse", "HEAD"); (top / held).parent.mkdir(parents=True, exist_ok=True)
plain(crate(""), top / held); by_stand(crate(stood_line), top / held)
text = (top / held).read_text()
def saved():
    got = h.facts(top, branch, "main", k, session="build-session", intent=(held, text), carried=[])["open"]
    return [e[len(held) + 1:][:2] for e in got if e.startswith(held)]
message = landingready.with_stands(top, name, fork, "Subject\n\nBody.\n\nCo-Authored-By: A\n")
check("Stood-Item: %s#D1 " % held in message, "the brief's stood item has its line: " + message)
git("rm", "-q", held); git("commit", "-qm", "brief removed"); git("reset", "-q", "--soft", fork)
git("commit", "-q", "--allow-empty", "-m", "curated")
check(saved() == ["D1", "D2"], "the saved brief, curated without the line, has both items open: %r" % saved())
git("commit", "-q", "--amend", "--allow-empty", "-m", message)
check(saved() == ["D2"], "  and with it the item that stood is answered: %r" % saved())
again = landingready.with_stands(top, name, fork, "Subject\n\nBody.\n\nCo-Authored-By: A\n")
check(again == message, "  a second preparation, the brief gone, carries the line")
stand.unlink(); commit(); plain(stand_doc(stood_line))
# an older keel without the stand road reads no item stood
class OldKeel:
    def __getattr__(self, name):
        if name == "standable":
            raise AttributeError(name)
        return getattr(h.keel_module(), name)
_text = stand.read_text(); _lines, _items, _ = h.keel_module().parse(_text)
check(h.stood(h.keel_module(), top, "x", "docs/stand.md", _items[0], _lines)
      and not h.stood(OldKeel(), top, "x", "docs/stand.md", _items[0], _lines), "an older keel reads no item stood")
stand.unlink(); commit()
# The reply reader (handover-settled-redo S1), on parsed text alone: which `>` reply settles the item above it. An item
# with no answer in its box, TEXT under it, then a second item and a feedback section it must not read into.
def settles(text, below="", item=0):
    lines, items, _ = k.parse("# Reader — design\n\nWritten by `architect`\n\n- **D1 — Where the label is cut.**\n  - A — left\n"
                              "  - B — right\n\n  Reversible: yes\n\n  ➤ Recommended: B\n\n  ➤ Answer:\n\n" + text
                              + "- **D2 — Next.**\n\n  ➤ Recommended: B\n\n  ➤ Answer:\n\n" + below)
    return h._reply_settles(k, items[item], lines)
def reply(lead, rest=" folded inward"):
    return "  > " + lead + rest + "\n\n"
done, words = reply("**Done.**"), "Done Applied Superseded Revised Checked Void Fixed Moot Accepted Built".split()
for word in words:
    check(all(settles(reply("**" + word + end + "**")) for end in (".", ":", ", 2026-11-02.", " 2026-11-02:", " (2026-10-28).")),
          "a reply led " + word + ", closed inside the bold, dated or not, settles its item")
    check(settles(reply("**" + word + "**", " by the plan's S2")) == (word == "Superseded"),
          "  and `**" + word + "** by …` " + ("settles too" if word == "Superseded" else "does not"))
for lead, rest in (("**Done**", " by half"), ("**Revised**", " by the skipper"), ("**Fixed**", " by tomorrow?"),
                   ("**Done**", " (2026-11-02)"), ("**Done (partly).**", ""), ("**Done, mostly.**", ""), ("**Done", " half.**"),
                   ("**Done, in part.**", ""), ("**Done**", " in part, the rest waits"), ("**Applied, not landed.**", ""),
                   ("**Applied, the owner's part waiting.**", ""), ("**Fixed, bar the names.**", ""),
                   ("**Superseded**", " in part"), ("**Superseded in part, 2026-10-25**", " by the launcher"),
                   ("**Applied the recommendation**", ", since the answer was blank"), ("**done.**", ""), ("Done.", ""),
                   ("**Taken as recommended (A)**", " — unanswered"), ("**Reopened.**", " the probe failed")):
    check(not settles(reply(lead, rest)), "a reply led `" + lead + rest[:12] + "` leaves the item open")
check(not settles(""), "an item with no reply is open")
owner = "  > **%s, 2026-11-02:** not yet\n\n" % k.OWNER
objections = {"another bold lead": reply("**Blocked.**"), "an underscored lead": reply("__Reopened.__"),
              "a design pass": reply("**Design pass.**"), "the owner's line": owner, "the owner's plain line": owner.replace("*", ""),
              "plain text": "  no, take A instead\n\n", "a plain quote of its own": "  > no, take A instead\n\n",
              "a quoted list": "  > - **Blocked.** no\n\n",
              "one lead quoting a settling one": reply("**Reopened.**", " Once built, write:\n  > ```\n  > **Done.** folded\n  > ```"), "a block with no colon line": "  ```\n  no, take A\n  ```\n\n",
              "an indented example": reply("**Reopened.**", " write:\n  >\n  >     **Done.** folded"),
              "an indented example outside the quote": "      > **Done.** folded\n\n", "one in tabs": reply("**Reopened.**", " write:\n  >\n  >\t\t**Done.** folded"),
              "an example in a fence on a list line": "  - ```\n    > **Done.** It runs:\n    ```\n\n",
              "a wrap below an abbreviation": reply("**Blocked.**", " Do not write e.g.\n  > **Done.** before the rerun"),
              "a wrap onto a settling word": reply("**Blocked.**", " The probe failed; do not write\n  > **Done.** before the rerun"),
              "a quote that opens with a fence": "  > ```\n  > no, take A\n  > ```\n\n"}
for label, text in objections.items():
    check(not settles(done + text), label + " below the reply takes the settle back")
    check(settles(reply("**Noted.**") + text + done), "  and above it does not")
    check(settles(done + text + reply("**Revised.**")), "  nor once a settling reply follows it")
for label, text in (("a wrapped line", "a wrap"), ("a wrap onto the owner's name", k.OWNER + " in chat on 2026-12-01."),
                    ("a second paragraph of one quote", "\n  > and the rest"), ("a quoted fence", "```\n  > **Reopened.** x\n  > ```"),
                    ("a word that starts with the owner's name", k.OWNER + "-approved wording"), ("a wrap onto a settling word", "**Done.** early"),
                    ("a wrap onto a bold word", "**right** edge now"), ("a bullet about the owner", "- " + k.OWNER + "'s answer A is in S3"), ("a dash and the owner's word", "— " + k.OWNER + "’s answer A"), ("a bold bullet", "- **Blocked.** was the old state"),
                    ("keel's own mark", "**Picked.** B")):
    check(settles(done.rstrip() + "\n  > " + text + "\n\n"), label + " changes nothing")
check(settles(done + reply("**Picked.**", " B")), "  nor does keel's mark in a quote of its own")
for above in (done, done.rstrip() + "\n"):
    check(not settles(above + reply("**Picked.**", " B\n  > no, hold this one")), "  but a line under that mark is no part of it")
check(not settles(done.rstrip() + "\n  > ```\n  > x\n\n  > no, take A instead\n\n"), "a blank line ends a quoted fence never closed")
for nested in ("  - S3 holds it:\n    > **Done.** folded\n  > ", "  > **Done.** folded\n> ", "  > **Done.** folded\n  >\n> "):
    check(not settles(nested + "no, take A instead\n\n"), "a quote left of the reply's own takes the settle back")
check(settles("  - S3 holds it:\n    > **Done.** folded\n    > inward\n\n"), "  and the reply's own next line does not")
# a `>` left of the one above may be a wrap (issue [reader-ragged-quote]): it begins no sentence, and joins a stand record
check(not settles("   > **Blocked.** The gate wants a reply that reads\n  > **Done.** and nobody wrote one.\n\n"), "a wrap onto a settling lead, one column left, settles nothing")
check(not settles("   > **Applied.**\n  > Stood 2026-12-06: no objection by x — B\n\n" + done), "  nor does a stand record wrapped so")
# issue [reader-left-quote-fence]: a quote left of an unclosed quoted fence takes a settle back, and settles nothing itself (`torn` below)
ragged = "  > **Done.** It ran:\n  > ```\n  > x\n%s> no, take A instead\n%s> ```\n\n"
check(not settles(ragged % ("", "")) and settles(ragged % ("  ", "  ")), "an objection left of a quoted fence never closed is read; in its column it is the fence's")
# below a quoted fence a left line ended, no words begin a sentence (they may be the fence's) until a quote of its own
torn = "    > **Blocked.** The gate wants a reply that reads:\n    > ```\n  > %s\n"
check(not any(settles(torn % t + "\n") for t in ("**Done.** folded", "x.\n  > **Done.** folded", "x\n  >\n  > **Done.** folded",
              "**Picked.** B\n  > **Done.** folded", "x\n  >   ```sh\n  >   cut -b\n  > **Done.** folded", "Run:\n  > - ```\n  > **Done.** folded")),
      "words left of a quoted fence never closed settle nothing")
check(settles(torn % "x" + "\n" + done), "  and a reply in a quote of its own below them does")
blocked = "  > **Blocked.** The gate wants a reply that reads:\n  >   ```\n"
check(not any(settles(blocked + t + "\n") for t in ("  > **Done.** folded\n", "    > **Done.** folded\n  > and lands\n")),
      "words left of the column of a quoted fence never closed settle nothing")
check(not settles("  > - ```sh\n  >   x\n    > **Done.** folded\n  > no, take A instead\n\n"), "an objection left of a reply below such a fence is read")
check(not any(settles(t + "  > **Done.** folded\n\n") for t in ("    ```\n", "    ```\n    x\n\n", "> ~~~\n  ```\n")) and settles("    ```\n    x\n    ```\n" + done),
      "a reply below a fence outside the quote that was never closed settles nothing; below a closed one it does")
check(not settles("  >1. ```sh\n  >   ```\n" + done), "`>1.` puts its fence where `> 1.` does")
check(settles("  > **Done.** It ran:\n  > ```\n   > x\n  > ```\n\n"), "a quoted fence whose inner line stands one column right is closed still")
check(settles("     > **Done.** folded\n\n") and settles("- item text\n\n" + done), "a quote five columns in is one still")
for gap in (" It failed.\n", " (It failed.)\n", " It failed!\n", " It failed\n  >\n", " It ran:\n  > ```\n  > x\n  > ```\n"):
    check(settles(reply("**Blocked.**", gap + "  > **Done.** Rerun.")), "a settling lead where a sentence begins settles")
for label, text in (("a bold lead", "**Blocked.** x"), ("an underscored lead", "__Reopened.__ x"),
                    ("a dated lead", "**2026-12-01:** no longer holds"), ("a lead in bold italics", "***Reopened.*** no"),
                    ("a lead behind a warning sign", "**⚠ Reopened.** no"), ("a lead in italics inside the bold", "**_Reopened._** no"),
                    ("a lead in a nested quote", "> **Reopened.** no"),
                    ("the owner's signed line", k.OWNER + ", 2026-11-02: not yet"),
                    ("the owner's line signed with a dash", k.OWNER + " — not yet, take A"),
                    ("a closed-up dash", k.OWNER + "—not yet"), ("a double hyphen", k.OWNER + " -- not yet"),
                    ("the owner's line in a list", "- **" + k.OWNER + ", 2026-12-01:** not yet"), ("in a nested quote", "> " + k.OWNER + ", 2026-12-01: not yet"),
                    ("the owner's colon", k.OWNER + ": not yet"), ("the owner's date in brackets", k.OWNER + " (2026-12-01): not yet"),
                    ("an en dash", k.OWNER + " – not yet"), ("the owner's numbered line", "1. " + k.OWNER + ", 2026-12-01: not yet"),
                    ("a signature on its own line", "not yet, take A\n  > — " + k.OWNER + ", 2026-12-01"),
                    ("a hyphen signature", "not yet, take A\n  > - " + k.OWNER), ("one with a full stop", "not yet\n  > - " + k.OWNER + "."),
                    ("the owner's underscored name", "_" + k.OWNER + "_: not yet"), ("in a bullet too", "- __" + k.OWNER + "__ — no"),
                    ("a quoted fence never closed, a later one below", "- ```sh\n  >   x\n  > **Blocked.** no\n  > ```sh\n  > y\n  > ```"), ("a quoted fence never closed", "- ```sh\n  >   x\n  > no, take A"),
                    ("a lead below a code-indented fence mark", "\n  >      ```\n  > **Blocked.** x"),
                    ("a lead below a fence on a list line", "1. ```sh\n  >    x\n  >    ```\n  > **Blocked.** x"),
                    ("a lead below a quoted fence", "```\n  > x\n  > ```\n  > **Blocked.** x")):
    check(not settles(done.rstrip() + "\n  > " + text + "\n\n"), label + " in the same quote takes the settle back")
code = "  ```\n  # fold it\n  D7 — no item\n  ```\n"
runs = "  > **Done.** Folded.\n  > It runs:\n"
for label, text, want in (("under its colon line", runs + code, True), ("a blank line between", runs + "\n" + code, True),
                          ("under a lead line's colon", "  > **Done.** It runs:\n" + code, True),
                          ("under a colon closed inside the bold", "  > **Done:**\n" + code, True), ("a bare `>` between", runs + "  >\n" + code, True),
                          ("under a later quote's colon", done + "  > But this is what I asked for:\n" + code, False),
                          ("a second colon line and its block", runs + code + "  > and then:\n" + code, False),
                          ("a quote touching the block", runs + code + "  > no, take A instead\n", False),
                          ("a settling reply touching the block", runs + code + done, True),
                          ("a second block", runs + code + "\n" + code, False), ("a second block, touching", runs + code + code, False),
                          ("a second block, the first one quoted", "  > **Done.** a:\n  > ```\n  > x\n  > ```\n  > and then:\n" + code, False),
                          ("a later reply's own", "  > **Done.** a:\n  > ```\n  > x\n  > ```\n\n" + runs + code, True),
                          ("under a mark's colon", runs + "\n  > **Picked.** B:\n" + code, False),
                          ("a second block of tildes", runs + code + code.replace("```", "~~~"), False),
                          ("a code-indented fence mark hiding an objection", runs + "\n        ```\n  no, take A\n", False),
                          ("a list line's, never closed, over an objection", runs + "  - ```sh\n    x\n\n  no, take A instead\n", False),
                          ("a list line's, closed", runs + "  - ```sh\n    x\n    ```\n", True), ("never closed", runs + "  ```\n  x\n", False),
                          ("a code example's `# comment` over a reopening", runs + "\n        # cut\n        cut = B\n\n" + reply("**Reopened.**"), False),
                          ("a code example's `# comment` over a settling reply", runs + "\n        # cut\n\n" + done, True),
                          ("a line without a colon", runs.replace(":\n", ".\n") + code, False),
                          ("an objection below the block", runs + code + "\n  no, take A instead\n", False),
                          ("a reply below a block", code + "\n" + done, True)):
    check(settles(text + "\n") == want, "a fenced block, " + label + ": " + ("settled" if want else "open"))
lines, items, _ = k.parse("```\nabove\n```\n\n- **D1 — One.**\n\n  ➤ Recommended: B\n\n  ➤ Answer:\n\n" + runs + code + code + "\n## Next\n")
check([b for _, b in h._below(k, items[0], lines)] == [0, 0] + [1] * 4 + [2] * 4 + [0],
      "_below numbers an item's own blocks from 1, touching ones apart, and a heading outside a fence ends it")
for record in ("2026-12-06: no objection by 2026-12-06 09:14 PST — B", "2026-12-06, the rest lost", ", no objection by 2026-12-06", ". Taken as recommended", "; no objection", " on 2026-12-06: no objection", "\n  > 2026-12-06: no objection — B"):
    check(not settles(reply("**Applied.**", " Stood " + record) + done), "a stand record is stood()'s, a damaged one too")
for lead, rest in (("**Applied.**", " Stood: taken as recommended"), ("**Applied:**", " Stood 2026-12-06: no objection"),
                   ("**Applied.**", " *Stood* 2026-12-06: no objection"), ("**Applied.**", "\n  > Stood\n  > 2026-12-06: no objection"), ("**Applied.**", " Stood"),
                   ("**Applied, 2026-12-06.**", " Stood: taken as recommended"), ("**Applied.**", "\n  > Stood 2026-12-06: no objection")):
    check(not settles(reply(lead, rest) + done), "  and an older undated one, a dated lead, a colon, a wrap after the lead")
check(settles(reply("**Superseded**", "\n  > by the plan's S2")), "`**Superseded**` wrapped before its `by` settles")
check(not settles(reply("**Superseded**", "\n\n  > by the plan's S2")), "  but not with the `by` in another quote")
check(not settles(reply("**Applied.**", " Stood - no objection") + done), "a stand record's spaced hyphen is a mark")
for rest in (" Stood up the label service on B", " Stood-in label service on B", " Stood down the old server", " Stood 2 labels up", " Stood\n  > up the service"):
    check(settles(reply("**Applied.**", rest)), "  a reply that only says `" + rest[1:12] + "` is none")
check(settles(reply("**Reopened.**", " the line is:\n  >\n  >     **Applied.** Stood 2026-12-06: x") + done), "  nor one shown as a code example")
# a fence never closed, over an objection: a later block's mark, under this item or anywhere below, never closes it for it
for mark in ("  - ```sh\n    x\n", "  ```sh\n  x\n"):
    for below in ("", "```mermaid\nx\n```\n"):
        check(not settles(runs + mark + "\n  > **Reopened.** no\n\n", below), "a fence never closed settles nothing, whatever stands below")
check(not settles(runs + "  - ```sh\n    x\n\n  no, take A\n\n  ```sh\n  y\n  ```\n"), "  nor with a second block under the item")
check(settles(runs + "  - ```sh\n    x\n    ```\n", "```mermaid\nx\n```\n"), "  and a closed one is the reply's own still")
# a fence closed left of its mark is closed; and whatever block the walk holds open, what keel reads as live ends it
check(settles(runs + "  ```sh\n  x\n```\n\n") and settles(runs + "    ```sh\n    x\n  ```\n\n"), "a fence closed left of its mark is closed")
check(settles(done.rstrip() + "\n  > ```\n  >x\n  > ```\n\n"), "  and a quoted fence holds a line with no space after its `>`")
blocked = "  > **Blocked.** The run is:\n  ```sh\n"
for text in (blocked + "  x\n```\n\n", blocked + "no, take A\n```\n\n"):
    for head in ("- **D2 — Two.**\n\n  ➤ Answer:\n\n", "## Open feedback\n\n", "**Open feedback**\n\n", "## Next\n\n"):
        lines, items, _ = k.parse("- **D1 — One.**\n\n  ➤ Answer:\n\n" + text + head + "  > Runs:\n  ```sh\n  y\n  ```\n" + done)
        check(not h._reply_settles(k, items[0], lines), "a reply below `" + head[:12].strip() + "` settles no item above it")
lines, items, _ = k.parse("# Reader — design\n\n- ```sh\n  x\n\n- **D1 — One.**\n\n  ➤ Answer:\n\n" + done)
check(h._reply_settles(k, items[0], lines), "a list line's fence never closed above an item leaves its reply read")
for above in ("Run:\n\n  ```sh\nx\n  ```\n\n", "- ```sh\n  x\n\n"):
    lines, items, _ = k.parse("# Reader — design\n\n" + above + "- **D1 — One.**\n\n  ➤ Answer:\n\n" + runs + code)
    check(h._reply_settles(k, items[0], lines) and max(b for _, b in h._below(k, items[0], lines)) == 1,
          "a fence above the item moves no number under it")
lines, items, _ = k.parse("- **D1 — One.**\n\n  ➤ Answer:\n\n" + runs + "  ```sh\n  x\n")
check(not h._reply_settles(k, items[0], lines), "a fence never closed by the doc's end settles nothing")
lines, items, _ = k.parse("- **D1 — One.**\n\n  ➤ Recommended: B\n\n  ➤ Answer:\n\n" + runs + "  ```\n  x\n\n- **D2 — Two.**\n\n  ➤ Answer:\n\n```\ny\n```\n")
check([b for _, b in h._below(k, items[0], lines)] == [0, 0, -1, -1, -1], "  and its walk ends at the next item")
check(settles("", done, 1) and not settles("", done), "a reply under the next item settles that one, nothing above it")
check(not settles("", "**Open feedback**\n\n" + done, 1), "  and one in the open feedback settles no item")
# The comparison with main (handover-settled-redo S2): facts(on_main=True) counts settled an item a session's reply settled
# at the base's tip and this branch left alone. main holds docs/main.md, D1 settled and D2 open; the branch edits its prose.
item = "- **D%d — %s.**\n  - A — left\n  - B — right\n\n  Reversible: yes\n\n  ➤ Recommended: B\n\n  ➤ Answer:\n\n"
reply_1, d1, prose = reply("**Done.**", " Landed: B"), item % (1, "Where the label is cut"), "The label overflows.\n"
def main_doc(one=reply_1, first=d1, two="", prose=prose):
    return "# Label — design\n\nWritten by `architect`\n\n" + prose + "\n" + first + one + item % (2, "Next") + two
def on(ref, text=None, rel="docs/main.md"):   # commit TEXT (None: no such doc) as `ref`'s next tip, whose name may be new
    git("checkout", "-qB", "s2-work", ref)
    path = top / rel
    path.unlink(missing_ok=True) if text is None else path.write_text(text)
    commit(); git("update-ref", "refs/heads/" + ref, "HEAD")
    git("checkout", "-q", "--detach")
def reads(text, now=None, then=main_doc(), keel=k, base="s2-main", rel="docs/main.md"):
    """The branch's open items with the flag, the branch holding TEXT where the doc forked at THEN and stands at NOW
    on `base`; the read without it must be main's, every unanswered item open, whatever the fixture."""
    for ref in ("s2-main", "s2-branch"):
        git("update-ref", "refs/heads/" + ref, "main")
    on("s2-main", then, rel); git("update-ref", "refs/heads/s2-branch", "s2-main")
    if now is not None:
        on("s2-main", now or None, rel)
    on("s2-branch", text, rel); git("checkout", "-qB", "s2-work", "s2-branch")
    off, flag = (h.facts(top, "claude/x/2026-12-23-sample", base, keel, **kw) for kw in ({}, {"on_main": True}))
    same = {x: v for x, v in off.items() if x != "open" and x != "titles"} == {x: v for x, v in flag.items() if x != "open" and x != "titles"}
    check(all(sorted(f["titles"]) == sorted(f["open"] + f["landing"]) for f in (off, flag)), "  (a title for each item listed, no other)")
    check(same and sorted(off["open"] + off["landing"]) == [rel + " D1", rel + " D2"], "  (flag off: both items count, as on main)")
    return flag["open"]
edited, both, d2 = "The label overflows its chip.\n", ["docs/main.md D1", "docs/main.md D2"], ["docs/main.md D2"]
check(reads(main_doc(prose=edited)) == d2, "an item settled on main and left alone is settled, the open one beside it is not")
check(reads(main_doc(prose=edited + "\n```sh\nx\n```\n")) == d2, "  with a fenced block added above it too")
check(reads(main_doc(prose=edited), now=main_doc(two=reply("**Blocked.**"))) == d2, "  and after main moved on elsewhere in the doc")
code = reply("**Done.**", " Run:") + "  ```sh\n  cut -b\n  ```\n\n"
check(reads(main_doc(code, prose=edited), then=main_doc(code)) == d2, "  its reply's own fenced block and all")
check(reads(main_doc(prose=edited), then=main_doc(""), now=main_doc()) == d2, "  and one main settled after the fork, its text here too")
def last(prose):   # the settled item closes the doc: git() strips the base copy's last blank line, the worktree's keeps it
    return "# Label — design\n\n" + prose + "\n" + item % (2, "Next") + d1 + reply_1
check(reads(last(edited), then=last(prose)) == d2, "  and where it is the doc's last item")
check(reads(last(edited) + "## Rollout\n\nMonday.\n", then=last(prose)) == d2, "  a section added below it too")
for what, text, then in (
        ("drops the blank line above the reply's block", main_doc(code.replace("Run:\n\n", "Run:\n")), main_doc(code)),
        ("types the reply", main_doc(), main_doc("")), ("changes the reply", main_doc(reply("**Done.**", " Landed: A")), main_doc()),
        ("adds a settling reply", main_doc(reply_1 + reply("**Checked.**")), main_doc()),
        ("adds keel's own mark", main_doc(reply_1 + "  > **Picked.** B\n\n"), main_doc()),
        ("rewrites the question", main_doc(first=d1.replace("label is cut", "archive goes")), main_doc()),
        ("rewrites an option", main_doc(first=d1.replace("— right", "— delete the archive")), main_doc()),
        ("rewrites the recommendation", main_doc(first=d1.replace("Recommended: B", "Recommended: A")), main_doc()),
        ("flips Reversible", main_doc(first=d1.replace("Reversible: yes", "Reversible: no")), main_doc()),
        ("rewrites the reply's block", main_doc(code.replace("-b", "-c")), main_doc(code)),
        ("objects below an indented heading", main_doc(reply_1 + "  ### Sam\n\n  > Sam: no, take A\n\n"), main_doc()),
        ("objects below an indented rule", main_doc(reply_1 + "  ---\n\n  no, take A\n\n"), main_doc()),
        ("splits the reply's quote", main_doc(reply_1.replace(" Landed", "\n\n  > Landed")), main_doc())):
    check(reads(text, then=then) == both, "an item is open once the branch " + what)
# what an indented heading, rule or marker hides from every reader here opens the item, on main's copy too
for cut in ("  ---\n\n" + reply("**Reopened.**", " the probe failed"), "  ### Sam\n\n  > Sam: no, take A\n\n",
            "\t### Sam\n\n  > Sam: no, take A\n\n", "\t---\n\n\tno, take A\n\n", "  ## Open feedback\n\n  no\n\n"):
    check(reads(main_doc(reply_1 + cut, prose=edited), then=main_doc(reply_1 + cut)) == both, "an item cut short by `" + cut[2:10].split("\n")[0] + "` is open, the same on main")
for head in (" ## Rollout\n\n", " ---\n\n"):   # left of the item's text Markdown ends the item, so nothing is hidden
    check(reads(main_doc(reply_1 + head, prose=edited), then=main_doc(reply_1 + head)) == d2, "`" + head.strip() + "` one space in cuts no item short")
def torn_doc(prose):   # a fence never closed above the reply: Markdown may count the reply as its code
    return "# Label — design\n\n" + item % (2, "Next") + d1 + "    ```\n    code\n\n" + reply_1 + "## Rollout\n\n" + prose
check(reads(torn_doc(edited), then=torn_doc(prose)) == both[::-1], "a reply below a fence never closed settles nothing, the same on main")
for what, now in (("reopened it", main_doc(reply_1 + reply("**Reopened.**", " the probe failed"))), ("took its reply back", main_doc("")),
                  ("reworded its question", main_doc(first=d1.replace("cut", "folded"))), ("dropped the item", main_doc("", "")),
                  ("dropped the doc", ""), ("holds the item twice, so the doc does not parse", main_doc(first=d1 + d1))):
    check(reads(main_doc(prose=edited), now=now) == both, "an item is open where main, since the fork, " + what)
# the same words on both sides settle nothing by themselves: the reply must settle, and keel count the item answered
for what, words in (("a reply that settles nothing", reply("**Taken as recommended (A)**", " — unanswered")), ("no reply", ""),
                    ("an answer keel's intake refused, a settling reply under it",
                     reply("**Reopened.**", " no listed option picked") + reply_1)):
    check(reads(main_doc(words, prose=edited), then=main_doc(words)) == both, "an item is open that holds, on main too, " + what)
# a base named as origin's main is read there: a reply only local main holds settles nothing
git("update-ref", "refs/remotes/origin/s2-main", "main")
check(reads(main_doc(prose=edited), base="origin/s2-main") == both, "a reply on local main alone settles nothing")
real_git = h.git
h.git = lambda t, *a: real_git(t, *(("show", "gone:x") if a[0] == "show" else a))
try:
    check(reads(main_doc(prose=edited)) == both, "a base whose doc does not read settles nothing")
finally:
    h.git = real_git
class Without:
    def __init__(self, name): self.gone = name
    def __getattr__(self, name):
        if name == self.gone:
            raise AttributeError(name)
        return getattr(k, name)
for name in ("Stop", "answered", "item_match", "is_feedback_marker", "ITEM_RE", "STOP_RE", "OWNER_RE", "PICKED_RE"):
    check(reads(main_doc(prose=edited), keel=Without(name)) == both, "an older keel without %s settles nothing" % name)
# a landing question the branch added (main holds the same item since, settled) keeps the landing road
land = item % (1, "Land this branch")
check(reads(main_doc(first=land, prose=edited), then=main_doc("", ""), now=main_doc(first=land)) == d2
      and h.facts(top, "claude/x/2026-12-23-sample", "s2-main", k, on_main=True)["landing"] == ["docs/main.md D1"],
      "a landing question settled on main stays on the landing road")
# a Record's old questions (answer-to-merged-branch-redo S2) are asked of nobody, so they hold no landing: judged on the fork's copy
banner = "> **Record.** Below is the design; an open item here is stale unless the chart says otherwise.\n\n"
def record_open(then, now, keel=k):
    on("s2-main", then); git("update-ref", "refs/heads/s2-branch", "s2-main"); on("s2-branch", now)
    git("checkout", "-qB", "s2-work", "s2-branch")
    return [h.facts(top, "claude/x/2026-12-23-sample", "s2-main", keel, on_main=flag)["open"] for flag in (False, True)]
was, now = main_doc("", prose=banner + prose), main_doc("", prose=banner + edited)
check(record_open(was, now) == [[], []], "a prose edit of main's Record leaves no question open")
check(record_open(was, now + item % (3, "New")) == [["docs/main.md D3"]] * 2, "  one the branch adds to it is open")
check(record_open(was, main_doc("", prose=edited)) == [both] * 2, "  and all are once the branch takes the banner off")
check(record_open(main_doc("", prose=prose), now) == [both] * 2, "  a banner the branch adds itself closes nothing")
check(record_open(was, now, Without("record_closed")) == [both] * 2, "  nor does any for a keel that knows none")
git("checkout", "-q", branch)
# park-prevention S5's narrow review: reply_stop reads judge()'s closing-line problem only when the lander asks
_after = "Built.\n\n" + common.IDLE_PREFIX + "built\n\nOne more thing: I'll also update the docs."
check(h.reply_stop(_after, common.ending, problem=True) == "its closing line is incomplete or followed by more work"
      and h.reply_stop(_after, common.ending) == "", "reply_stop reads a line run past its close only with problem=True")
# quoted-stop-mark (logbook #6665): ⚠ inside a closed col-0 backtick fence or clean single-line code span does not hold;
# plain text, quotes, unclosed fences/spans, and suspect/indented/nested/HTML/link Markdown fail closed and still hold
_clean = {"open": [], "landing": [], "stamps": [], "owed": [], "wip": set(), "titles": {},
          "top": str(top), "relays": [], "asked": []}
for label, body in (
        ("a code span quoting a feature string", "Built: the tool prints `⚠ not pushed` when its push fails."),
        ("a double-backtick code span", "Built: the log writes `` `⚠` `` on a dry run."),
        ("a code span after an escaped backslash", r"Escaped \\`⚠ ok` done."),
        ("a code span after an escaped backtick", r"Literal \``⚠ ok` done."),
        ("a tight bullet list with code spans", "- Fixed `foo` in `a.py`\n- Fixed `⚠ not pushed` in `handover.py`"),
        ("a GFM table cell code span", "| Check | Status |\n| --- | --- |\n| push fail | `⚠ not pushed` |"),
        ("a fenced block", "Output:\n```sh\n⚠ build incomplete\n```\nAll checks passed."),
        ("a CRLF fenced block", "Output:\r\n```sh\r\n⚠ build incomplete\r\n```\r\nAll checks passed."),
        ("a four-backtick fence holding three backticks", "Example:\n````md\n```\n⚠ inside\n```\n````\nDone."),
        ("the middle of a > line", "> `stop` is the waiter's word for a ⚠ line none of its gates matched"),
        ("a > line with plain text before the mark", "> Carry line: printed ⚠ when it stopped."),
        ("a > list and emphasis line with text before the mark", "> - **Note:** printed ⚠ when it stopped."),
        ("a > italic label before the mark", "> *Note:* ⚠ in the middle."),
        ("nested > markers with text before the mark", "> > quoted prose ⚠ inside"),
        ("two > lines both carrying mid-line marks", "> first ⚠ line\n> second ⚠ line"),
        ("a > line with a code span before the mark", "> `foo` ⚠"),
        ("an indented > line with text before the mark", "  > quoted prose ⚠ inside")):
    reply = body + "\n\n" + common.HANDOVER_LINE
    check(h.reply_stop(reply, common.ending) == "" and h.judge(reply, _clean, common.ending) == "",
          "quoted-stop-mark ignores ⚠ in " + label)
for label, body in (
        ("plain text beside a code span", "Quoted `⚠ ok`, but ⚠ build incomplete."),
        ("plain text between two fences", "```\n```\n⚠ real stop\n```\nother\n```"),
        ("plain text after a list-item fence closed at col 0", "- ```sh\n  echo ok\n```\ngit status\n```\n\n⚠ build incomplete\n\n```sh\necho done\n```"),
        ("plain text after an ordered list-item fence closed at col 0", "1. ```sh\n   echo ok\n```\ngit status\n```\n\n⚠ build incomplete\n\n```sh\necho done\n```"),
        ("plain text after an indented list-item fence closed at col 0", "- Item:\n  ```sh\n  echo ok\n```\ngit status\n```\n\n⚠ build incomplete\n\n```sh\necho done\n```"),
        ("unclosed 2-space fence with 4-space literal fence", "Output:\n  ```sh\n  echo ok\n    ```\n  echo `⚠ not pushed`"),
        ("unclosed 4-space list fence holding a code span", "- item\n    ```sh\n    echo `⚠ stop`"),
        ("closed 4-space list fence before col-0 fences", "- item\n    ```sh\n    echo ok\n  ```\n```\necho 1\n```\n\n⚠ build incomplete\n\n```sh\ngit status\n```"),
        ("plain text after 2-space fence with 4-space literal fence", "  ```md\n  Example:\n    ```\n```\n\n⚠ build incomplete\n\n```sh\ngit status\n```"),
        ("plain text after tilde fence holding backticks", "  ~~~md\n    ~~~\n```sh\n~~~\n\n⚠ build incomplete\n\n```sh\ngit status\n```"),
        ("plain text after mid-paragraph ordered list fence", "See the list:\n2. ```sh\n   echo ok\n   ```\necho 1\n```\n\n⚠ build incomplete\n\n```sh\ngit status\n```"),
        ("unclosed backtick before Setext underline", "Note `unclosed\n--\nSee `foo` — ⚠ build incomplete, see `bar`."),
        ("multi-line code span across non-interrupting list item", "Checked `version\n2. 0` — ⚠ build incomplete, see `bar`."),
        ("multi-line code span across blockquote equals", "> Checked `foo\n===\nbar` — ⚠ build incomplete, see `baz`."),
        ("indented code with space+tab before code spans", " \techo `unclosed\n`foo` — ⚠ build incomplete — `bar`"),
        ("4-space list continuation holding multi-line span", "- item\n\n    Check `first\n  second` — ⚠ build incomplete — `bar`"),
        ("HTML comment hiding a fence before live ⚠", "<!--\n```\n-->\n⚠ build incomplete\n```sh\necho ok\n```"),
        ("HTML comment/autolink/tag/link-ref before code spans", 'See <https://example.com/`>\n`foo` — ⚠ build incomplete — `bar`'),
        ("inline HTML attribute backtick before code spans", 'See <a title="`">x</a>\n`foo` — ⚠ build incomplete — `bar`'),
        ("link ref def backtick before code spans", '[ref]: /url "`"\n`foo` — ⚠ build incomplete — `bar`'),
        ("inline link titles bracketing live ⚠", '[link](/url "`") — ⚠ build incomplete — [link2](/url "`")'),
        ("indented code block in blockquote", ">     echo `⚠ not pushed`"),
        ("plain text after escaped backslash and span", r"Escaped \\`foo` — ⚠ build incomplete, see `bar`."),
        ("plain text after escaped backtick and span", r"Literal \``foo` — ⚠ build incomplete, see `bar`."),
        ("escaped stop mark", r"Escaped \⚠ build incomplete."),
        ("GFM table cell bracketed by unpaired backticks", "| Before | Status | After |\n| --- | --- | --- |\n| echo `foo | ⚠ build incomplete | echo `bar |"),
        ("GFM table header bracketed by unpaired backticks", "| `foo | ⚠ build incomplete | bar` |\n| --- | --- | --- |\n| 1 | 2 | 3 |"),
        ("an unclosed fence", "Output:\n```\n⚠ unclosed fence"),
        ("an unclosed fence holding a code span", "Output:\n```sh\necho `⚠ not pushed`"),
        ("an unclosed four-backtick fence with three backticks", "Output:\n````\n⚠ unclosed\n```"),
        ("an unclosed code span", "Unclosed `⚠ code span"),
        ("quotation marks", 'It printed "⚠ stop" in quotes.'),
        ("a multi-line code span", "Spans `line 1\n⚠ line 2` still hold."),
        ("a > line opening with ⚠", "> ⚠ build incomplete"),
        ("a > line opening immediately with ⚠", ">⚠ build incomplete"),
        ("a nested > line opening with ⚠", "> > ⚠ build incomplete"),
        ("a > bullet line opening with ⚠", "> - ⚠ build incomplete"),
        ("a > ordered list line opening with ⚠", "> 1. ⚠ build incomplete"),
        ("a > bold line opening with ⚠", "> **⚠** build incomplete"),
        ("a > bullet bold line opening with ⚠", "> - **⚠** build incomplete"),
        ("a > escaped mark opening the line", r"> \⚠ build incomplete"),
        ("a > heading opening with ⚠", "> ## ⚠ build incomplete"),
        ("plain text beside a quoted mid-line mark", "> `stop` is the waiter's word for a ⚠ line\n⚠ real stop"),
        ("plain text before a quoted mid-line mark", "⚠ real stop\n> `stop` is the waiter's word for a ⚠ line"),
        ("a mid-line mark followed by an opening > mark", "> first ⚠ line\n> ⚠ second line"),
        ("a quote's continuation line with no >", "> quoted start\ncontinuation ⚠ without marker"),
        ("a quoted mid-line mark followed by a continuation with no >", "> first ⚠ line\ncontinuation ⚠ without marker"),
        ("a > line followed by a bare > line opening with ⚠ in the second paragraph", "> ok ⚠\n\n> ⚠ stop"),
        ("a > line with an unclosed backtick beside a mid-line mark", "> `unclosed\n> prose ⚠"),
        ("a > no-break space before ⚠", ">\u00a0⚠ stop"),
        ("a > zero-width space before ⚠", "> \u200b⚠ stop"),
        ("a > character reference before ⚠", "> &nbsp;⚠ stop"),
        ("a > table's first cell", "> | ⚠ step 3 | blocked |"),
        ("a > bullet sign before ⚠", "> • ⚠ stop"),
        ("a > list number or letter hard against ⚠", "> 1.⚠ stop\n> a) ⚠ stop"),
        ("a > bracket before ⚠", "> (⚠ stop)"),
        ("a > emoji before ⚠", "> 🛑 ⚠ stop"),
        ("a > escaped marker before ⚠", r"> \*⚠ stop"),
        ("a > line cut by a line separator", "> quoted\u2028⚠ stop"),
        ("a > line cut by a form feed", "> quoted\f⚠ stop"),
        ("a plain greater-than sign", ">50 MB log, so ⚠ not pushed")):
    reply = body + "\n\n" + common.HANDOVER_LINE
    check(h.reply_stop(reply, common.ending) == "its last reply contains a ⚠ stop"
          and h.judge(reply, _clean, common.ending) == "its last reply contains a ⚠ stop",
          "quoted-stop-mark still holds on ⚠ in " + label)
import time as _time
_t0 = _time.process_time()
check(h.reply_stop(("-   " * 40) + "\n\n" + common.HANDOVER_LINE, common.ending) == "" and h.reply_stop(("\\a" * 40000) + " `⚠`\n\n" + common.HANDOVER_LINE, common.ending) == ""
      and h.reply_stop(("-   " * 40) + "-\n\n⚠ build incomplete\n\n" + common.HANDOVER_LINE, common.ending) == "its last reply contains a ⚠ stop"
      and h.reply_stop("> " + ("-   " * 10000) + "x ⚠\n\n" + common.HANDOVER_LINE, common.ending) == ""
      and h.reply_stop("> " + ("-   " * 5000) + "x" + ("⚠" * 5000) + "\n\n" + common.HANDOVER_LINE, common.ending) == ""
      and h.reply_stop("> " + ("-   " * 2500) + "x" + (" `a` ⚠" * 1000) + "\n\n" + common.HANDOVER_LINE, common.ending) == ""
      and h.reply_stop("> x" + ("⚠" * 20000) + "\n\n" + common.HANDOVER_LINE, common.ending) == ""
      and (_time.process_time() - _t0) < 0.5, "quoted-stop-mark stays linear on spaced markers, backslash runs, and multi-mark lines")
# bare-waiting-line (logbook #6401): a clean vendor build whose last turn recorded `done` hands over when its last line
# is a bare closing line with no reason after it; every other hold and every non-vendor / non-done build holds as before
bare_wait = common.ADDRESS + "THIS SESSION IS WAITING FOR SOMETHING"
bare_idle = common.ADDRESS + "THIS SESSION IS WAITING FOR NOTHING"
clean_facts = {"open": [], "landing": [], "stamps": [], "owed": [], "wip": set(), "titles": {},
               "top": str(top), "relays": [], "asked": []}
for line in (bare_wait, "⏳ " + bare_wait, common.PENDING_PREFIX.rstrip(), bare_wait + ".", bare_idle, "✅ " + bare_idle):
    reply = "Built and checked.\n\n" + line
    check(h.judge(reply, clean_facts, common.ending, bare_closing=True) == "",
          "bare closing line hands over with bare_closing=True: " + line)
    check(h.judge(reply, clean_facts, common.ending) == "its closing line is incomplete or followed by more work",
          "bare closing line still holds without bare_closing (Claude / no typed done): " + line)
check(h.reply_stop("Built and checked.\n\n" + bare_wait, common.ending, problem=True)
      == "its closing line is incomplete or followed by more work",
      "reply_stop(problem=True) still holds on a bare closing line for builds no hand-over judged")
for label, reply, extra_facts, want in (
        ("a ⚠ stop", "⚠ build incomplete\n\n" + bare_wait, {}, "⚠ stop"),
        ("a Do-this-now step", "Built.\n\n## Do this now\n\n```\nmake token\n```\n\n" + bare_wait, {}, "Do-this-now"),
        ("a note for the owner", "Built.\n\n" + common.FINISH_LINES[1], {}, "note for the owner"),
        ("work moved elsewhere", "Built.\n\n" + common.ADDRESS + "THIS SESSION MOVED TO laptop — CLOSE THIS TAB. THE WORK CONTINUES THERE.", {}, "moved its work"),
        ("a line that gives a reason", "Built.\n\n" + common.PENDING_PREFIX + "the integration check", {}, "waits on its own work"),
        ("a line with a hyphen reason", "Built.\n\n" + bare_wait + " - the integration check", {}, "incomplete or followed by more work"),
        ("WAITING FOR YOU with a reason", "Built.\n\n" + common.WAITING_PREFIX + "your decision on D1", {}, "stops for the owner"),
        ("WAITING FOR YOU without a reason", "Built.\n\n" + common.ADDRESS + "THIS SESSION IS WAITING FOR YOU", {}, "incomplete or followed by more work"),
        ("WAITING FOR YOU with trailing dash", "Built.\n\n" + common.WAITING_PREFIX.rstrip(), {}, "incomplete or followed by more work"),
        ("a bare WAITING FOR YOU above the bare line", "Built.\n\n" + common.ADDRESS + "THIS SESSION IS WAITING FOR YOU\n\n⏳ " + bare_wait, {}, "incomplete or followed by more work"),
        ("a stop mark on bare WAITING FOR SOMETHING", "Built.\n\n🛑 " + bare_wait, {}, "incomplete or followed by more work"),
        ("a bare THIS SESSION IS DONE", "Built.\n\n" + common.ADDRESS + "THIS SESSION IS DONE", {}, "incomplete or followed by more work"),
        ("an open question", "Built.\n\n" + bare_wait, {"open": ["docs/design.md D1"]}, "open for the owner"),
        ("an unanswered relay", "Built.\n\n" + bare_wait, {"asked": [{"rel": "docs/design.md", "item": "D2"}]}, "no settled answer"),
        ("an open step", "Built.\n\n" + bare_wait, {"owed": [("docs/course.md", "S3", "wip")], "stamps": ["docs/course.md S3 — wip"], "wip": {("docs/course.md", "S3")}}, "open steps"),
        ("text after the hand-over line", "Built.\n\n" + common.HANDOVER_LINE + "\n\nMore work to do.", {}, "incomplete or followed by more work"),
        ("text after an idle line", _after, {}, "incomplete or followed by more work")):
    got = h.judge(reply, dict(clean_facts, **extra_facts), common.ending, bare_closing=True)
    check(want in got, "bare_closing=True still holds on %s (%s)" % (label, got))
# dispatch's _judge_build_proof: only a clean vendor build with typed result `done` passes a bare closing line
clean_br = "claude/buildbox/2026-12-26-bare-wait"
git("checkout", "-qb", clean_br, "main")
(top / "file").write_text("base\nupdated\n")
git("add", "file"); git("commit", "-qm", "clean build")
clean_tip = git("rev-parse", "HEAD")
orig_branch, branch = branch, clean_br
ask_file.unlink(missing_ok=True)
for road in ("headless", "rc"):
    _, ok_claude = build_end("Built.\n\n" + bare_wait, road, record={"result": {"outcome": "done", "tip": clean_tip}})
    check(ok_claude == "0", "Claude %s build holds on bare closing line even with a result field" % road)
for label, rec, want_ok in (
        ("clean vendor with done result", {"mode": "vendor", "outcome": "clean", "tip": clean_tip, "result": {"outcome": "done", "tip": clean_tip}, "last_answer": "Built.\n\n" + bare_wait}, "1"),
        ("vendor with no result", {"mode": "vendor", "outcome": "clean", "tip": clean_tip, "last_answer": "Built.\n\n" + bare_wait}, "0"),
        ("vendor with non-done result", {"mode": "vendor", "outcome": "clean", "tip": clean_tip, "result": {"outcome": "no result", "why": "no result"}, "last_answer": "Built.\n\n" + bare_wait}, "0"),
        ("vendor with non-clean outcome", {"mode": "vendor", "outcome": "held", "tip": clean_tip, "result": {"outcome": "done", "tip": clean_tip}, "last_answer": "Built.\n\n" + bare_wait}, "0")):
    _, ok_v = build_end("Built.\n\n" + bare_wait, "headless", record=rec)
    check(ok_v == want_ok, "_judge_build_proof on %s -> %s" % (label, ok_v))
proof_script = scratch / "proof.sh"
proof_script.write_text(functions + '\nstate=$1; wt=$2; branch=$3; core=$4; here=$5; Q=$6; repo=$7; '
                        'sid=build-session; p_keel=""; dforge=none; end_on_main=0\n_judge_build_proof "$8"\n')
for label, reply, want_v, want_code in (
        ("code-quoted mark ending on FINISH_LINES[1]", "Built: prints `⚠ x`.\n\n" + common.FINISH_LINES[1], "note", "note"),
        ("blockquoted mid-line mark ending on FINISH_LINES[1]", "> `stop` is for a ⚠ line.\n\n" + common.FINISH_LINES[1], "note", "note"),
        ("plain mark ending on FINISH_LINES[1]", "Built: prints ⚠ x.\n\n" + common.FINISH_LINES[1], "unproved", "judge"),
        ("blockquoted opening mark ending on FINISH_LINES[1]", "> ⚠ x\n\n" + common.FINISH_LINES[1], "unproved", "judge")):
    state.write_text(json.dumps({"session": "build-session", "mode": "headless", "last_answer": reply}))
    transcript.write_text(json.dumps({"type": "assistant", "message": {
        "model": "opus", "content": [{"type": "text", "text": reply}]}}, separators=(",", ":")) + "\n")
    pr = subprocess.run(["bash", str(proof_script), str(state), str(top), clean_br, str(Path(common.__file__).parent),
                         str(Path(sys.argv[1]).parent), str(queue), str(queue_repo), clean_tip],
                        capture_output=True, text=True)
    assert pr.returncode == 0, pr.stderr
    got_code = Path(str(state) + ".proof-why").read_text().split("\t")[0].strip()
    check(pr.stdout.strip() == want_v and got_code == want_code,
          "_judge_build_proof on %s -> %s/%s" % (label, pr.stdout.strip(), got_code))
# an open D-item under a bare line settles as before (a park, never an `ask`): the bare line is excused for a landing alone
(top / "docs/open-bare.md").write_text(digest("Choose storage"))
git("add", "."); git("commit", "-qm", "an open D-item")
clean_tip = git("rev-parse", "HEAD")
for label, last, want_code in (("a bare line", bare_wait, "judge"), ("the hand-over line", common.HANDOVER_LINE, "ask")):
    build_end("Built.\n\n" + last, "headless", record={
        "mode": "vendor", "outcome": "clean", "tip": clean_tip, "result": {"outcome": "done", "tip": clean_tip},
        "launch": "no launch — open for the owner: docs/open-bare.md D1", "last_answer": "Built.\n\n" + last})
    got = Path(str(state) + ".proof-why").read_text().split("\t")[0].strip()
    check(got == want_code, "an open D-item under %s is refused as `%s` (%s)" % (label, want_code, got))
branch = orig_branch
git("checkout", "-q", branch)
print("handover: %d checks, all passed" % checks)
PY
[ $? = 0 ] || exit 1
# handover-settled-redo S3: a run's end reads its mode once (`_end_mode`), before the build's first judge. Dispatch's own
# queue_ended, yolo_judge and yolo_launch run on a stub `autofinish` that counts its calls and answers one verdict.
for f in queue_ended _end_mode yolo_judge yolo_launch; do sed -n "/^$f() {/,/^}/p" "$B/dispatch"; done > "$T/end-mode.sh"
cat > "$T/end-af.py" <<'PY'
import json, os, sys
with open(os.environ["CALLS"], "a") as f:
    f.write(" ".join(sys.argv[1:3]) + "\n")
if os.environ["AF_EXIT"] != "0":
    sys.exit("boom")
now, wait = os.environ["NOW"], os.environ["WAIT"]
unread = now in ("unreadable", "torn")
print("no verdict" if now == "garbled" else json.dumps({
    "mode": None if unread else now, "mode_unreadable": unread, "verdict": "waits",
    "why": "a step waits" + (", read after its settle" if "ended" in open(os.environ["CALLS"]).read() else ""),
    "wait_kind": {"unreadable": "mode", "torn": "registry"}.get(now, wait),
    "gate_why": "x" * int(os.environ.get("PAD") or 0)}))
PY
printf 'import os, sys; print(sys.argv[1], file=open(os.environ["CALLS"], "a"))\n' > "$T/end-q.py"
end_mode() {   # START NOW [VAR=VALUE ...] -> "<calls>[ before its first judge] on=<end_on_main>: <its declines>"
  (
    export CALLS="$T/end-calls" AF_EXIT=0 WAIT=scheduled KIND=clean NOW=$2; : > "$CALLS"
    unset DISPATCH_QUEUE_JOB
    trap '' PIPE   # as a CI runner starts its steps: a writer left early says so on stderr
    mode=$1; mode_own=$1; mode_torn=0; rc=0; yolo=0; handed=0; fromq=x; p_keel=""; said=""; first=""
    [ "$1" = default ] && handed=1; [ "$1" = yolo ] && yolo=1
    shift 2; for v in "$@"; do export "${v?}"; done
    . "$T/end-mode.sh"
    start=0; probe=0; sid=s1; claim_lost=0; repo=$T; wt=$T; branch=claude/h/2026-12-23-x; here=$T; core=$T; dforge=none
    state=$T/end-state.json; echo '{}' > "$state"; Q=$T/end-q.py; AF=$T/end-af.py; AFRUN=$T/none; self_host=h; qctx=(--host h)
    ho_judged=0; ho_spec_defer=0; ho_declined=0
    requeued_end() { return 1; }; lease_lost_end() { return 1; }; queue_on() { [ -n "$fromq" ]; }; _stale_salvage() { :; }
    note_launch() { :; }; no_handover() { said="${said}[no-handover]"; }; declined() { said="${said}[$1]"; ho_declined=1; }
    _head_origin_tip() { echo "$(printf 'a%.0s' 1 2 3 4 5 6 7 8) 1"; }
    calls() { grep -c '^landing ' "$CALLS"; }
    _classify_build_end() {   # its peek names a relayed or stopped end alone
      [ "${2:-}" != peek ] || [ "$KIND" != clean ] || return 0
      calls > "$T/end-first"; printf '%s\x1f\x1f\x1f0\x1f\n' "$KIND"
    }
    rm -f "$T/end-first"
    queue_ended rc 2>/dev/null; yolo_launch "$rc"
    [ "$(cat "$T/end-first" 2>/dev/null)" = 1 ] && first=" before its first judge"
    echo "$(calls)$first on=${end_on_main:-0}: $said"
  )
}
fails=0
end_is() {   # LABEL WANT START NOW [VAR=VALUE ...]
  local label=$1 want=$2 got; shift 2; got=$(end_mode "$@" 2>&1)
  if [ "$got" = "$want" ]; then echo "  ok   $label"; else echo "  FAIL $label: $got"; fails=$((fails + 1)); fi
}
F="1 before its first judge"; now_is() { echo "[the mode is now $1 (plan.json): the sweep judges it under that mode's rules]"; }
end_is "a default run still default reads its mode once, the flag on" "$F on=1: [a step waits]" default default
end_is "  one with no hand-over too" "$F on=1: [no-handover]" default default handed=0
end_is "  and an ask run still ask" "$F on=1: [no-handover]" ask ask
for now in dnd yolo; do
  end_is "a default run raised to $now: off, its decline as before" "$F on=0: [a step waits]" default $now
  end_is "  an ask run raised to $now" "$F on=0: [no-handover]" ask $now
done
end_is "a default run lowered to ask: off" "$F on=0: $(now_is ask)" default ask
end_is "an ask run raised to default: off" "$F on=0: [no-handover]" ask default
end_is "a run lowered by its ship's ceiling, its session's word another: off" "$F on=0: [no-handover]" ask ask mode_own=default
end_is "a mode that does not read: off" "$F on=0: $(now_is unreadable)" default unreadable
end_is "  a torn registry" "$F on=0: $(now_is ask)" default torn
end_is "a start mode read torn: off" "$F on=0: [no-handover]" ask ask mode_torn=1
unread() { echo "== its landing mode did not read ($1): any item a reply settled on main reads open"; }
end_is "a landing read that fails: off, declined in the same words, never asked again" \
  "$(unread "autofinish landing exit 1: boom")
$F on=0: [its launch gate failed (autofinish landing exit 1: boom)]" default default AF_EXIT=1
end_is "  one of an ask run, whose log alone says so" "$(unread "autofinish landing exit 1: boom")
$F on=0: [no-handover]" ask ask AF_EXIT=1
end_is "  one whose verdict does not read" "$(unread "unreadable landing verdict")
$F on=0: [its launch gate failed (unreadable landing verdict)]" default garbled
for now in dnd yolo; do
  end_is "a run started $now: read by its launch's judge alone, off" "1 on=0: [a step waits]" $now $now
done
end_is "  one lowered to default" "1 on=0: $(now_is default)" yolo default
end_is "a run that exited 4: no read, off" "0 on=0: [the build run ended with 4]" default default rc=4
end_is "a relayed end: read by its launch's judge alone, once the settle holds the queue's entry" \
  "1 on=1: [a step waits, read after its settle]" default default KIND=relayed
end_is "  one with no hand-over: no read" "0 on=0: [no-handover]" ask ask KIND=relayed
end_is "a run stopped for its landing: no read before its end word" "0 on=0: " default default KIND=stopped
end_is "a host with no queue: the launch's judge reads it, once" "1 on=1: [a step waits]" default default fromq=
# past a pipe's 64 KB, a writer its reader leaves early always fails: the race a busy runner lost on a short verdict
end_is "  its verdict longer than a pipe holds: nothing on stderr" "1 on=1: [a step waits]" default default fromq= PAD=70000
# nor from a temp file, which a full disk or a sandbox refuses: the end would stop before the queue hears of it
case "$(sed -n '/^_end_mode() {/,/^}/p' "$B/dispatch")" in
  *'<<'*) echo "  FAIL _end_mode reads through a heredoc or here-string"; fails=$((fails + 1));;
  *_end_mode*) echo "  ok   _end_mode needs no temp file for its verdict";;
  *) echo "  FAIL _end_mode was not found in dispatch"; fails=$((fails + 1));;
esac
printf '%s\n' '{"session": "peek", "mode": "rc", "closing": "relayed"}' > "$T/peek-r"
printf '%s\n' '{"session": "peek", "mode": "rc", "end_reason": "ended for its landing (autofinish)"}' > "$T/peek-s"
printf '%s\n' '{"session": "peek", "mode": "rc", "end_reason": "killed"}' > "$T/peek-k"
sed -n '/^_classify_build_end() {/,/^}/p' "$B/dispatch" > "$T/peek.sh"
peek() { (. "$T/peek.sh"; state=$T/peek-$1 wt=$T sid=peek core="" here=$T branch=b Q=q rc=0; _classify_build_end rc "${2:-}" | tr '\037' ' '); }
got="$(peek r peek)|$(peek s peek)|$(peek k peek)|$(peek k)"
if [ "$got" = "relayed   0 |stopped   0 ended for its landing (autofinish)||failed host ended-abnormal 0 killed" ]; then
  echo "  ok   the classifier's peek names a relayed and a stopped end, and nothing it would judge"
else echo "  FAIL the classifier's peek: $got"; fails=$((fails + 1)); fi
sed '/^_end_mode() {/,/^}/d' "$T/end-mode.sh" > "$T/end-mode.sh.cut"; mv "$T/end-mode.sh.cut" "$T/end-mode.sh"
end_is "a case that extracts the end without _end_mode reads 0" "0 on=0: [no-handover]" ask ask
[ $fails = 0 ] || { echo "handover: $fails FAILED"; exit 1; }
# handover-settled-redo S4: the whole end of a Claude build beside a D-item a session's reply settled on main, through
# dispatch's own functions, with a stub landing verdict, queue and autofinish-run: the word each ending sends the queue.
for f in jobs queue_ended queue_declined _end_mode yolo_judge yolo_launch _classify_build_end _judge_build_proof _head_origin_tip \
    _ask_settle _ask_brief_on_head _ask_origin_tip _ask_git note_launch declined no_handover; do
  sed -n "/^$f() {/,/^}/p" "$B/dispatch"
done > "$T/settle-fns.sh"
E=$T/settle; mkdir -p "$E"; core=$(cd "$B/../../regatta/hooks" && pwd)
eb=claude/h/2026-12-22-x; end_kinds="built hand stamp land next qnext sched queued"
settle_repo() {   # NAME: a build of one prose line beside the settled item; `land` adds its own landing question
  (
    export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
    git init -q -b main "$E/$1"; cd "$E/$1" || exit 1; mkdir -p docs/handoff
    item='- **D%s — %s**\n  - A — land\n  - B — hold\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n\n'
    # shellcheck disable=SC2059  # the item's own format
    { printf '# Label — design\n\nIt overflows.\n\n'; printf -- "$item" 1 'Which way.'; printf '  > **Done.** Landed: A\n'; } > docs/d.md
    git add .; git commit -qm base; git checkout -q -b "$eb"
    sed 's/^It overflows\.$/It overflows its chip./' docs/d.md > d.new; mv d.new docs/d.md
    printf 'Task: build it\nSteps: S1 of docs/plan.md\n' > docs/handoff/2026-12-22-x.md
    # shellcheck disable=SC2059  # the item's own format
    [ "$1" != land ] || { printf '# Build digest\n\n'; printf -- "$item" 9 'Land this branch now?'; } > docs/land.md
    git add .; git commit -qm build; git clone -q --bare . "$E/$1.git"; git remote add origin "$E/$1.git"; git fetch -q origin
  )
}
settle_repo plain; settle_repo land
python3 - "$core" "$E" "$eb" <<'PY'
import json, os, sys
sys.path.insert(0, sys.argv[1])
import common
p, branch = common.PENDING_PREFIX, sys.argv[3]
ends = {"built": "Built and checked.", "hand": common.HANDOVER_LINE, "stamp": p + "stamp S1 in docs/plan.md",
        "land": common.WAITING_PREFIX + "D9 in docs/land.md (Land this branch now?)",
        "next": p + "queued %s (normal); the next step waits for a run to end; the skipper finishes it" % branch}
ends.update(qnext=ends["next"], sched=ends["built"], queued=ends["built"], note=common.FINISH_LINES[1], held=ends["built"])
os.makedirs(sys.argv[2] + "/cfg/projects/p")
for kind, end in ends.items():
    text = "Built.\n\n" + end
    with open("%s/%s.state" % (sys.argv[2], kind), "w") as f:
        json.dump({"session": "s-" + kind, "mode": "headless", "last_answer": text}, f)
    with open("%s/cfg/projects/p/s-%s.jsonl" % (sys.argv[2], kind), "w") as f:
        f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}, separators=(",", ":")) + "\n")
PY
cat > "$E/af.py" <<'PY'
import json, os, sys
now, kind = os.environ["NOW"], os.environ["KIND"]
if now == "failed":
    sys.exit("boom")
wait = {"next": "next", "sched": "scheduled", "queued": "queued"}.get(kind, "d-items")
print(json.dumps({"mode": None if now == "unreadable" else now, "mode_unreadable": now == "unreadable", "verdict": "waits",
                  "wait_kind": "mode" if now == "unreadable" else wait, "why": "a step waits", "landings_on": True,
                  "open_items": "docs/d.md D1"}))
PY
cat > "$E/q.py" <<'PY'
import json, os, sys
a = sys.argv[1:]
if a[0] != "ended":   # the queue's own list: this run's recorded next step, or a queue that does not read
    if os.environ["KIND"] == "queued":
        sys.exit(1)
    row = {"repo": os.environ["WT"], "branch": os.environ["EB"], "state": "running", "session": "s-qnext", "next": {"by": "s-qnext"}}
    print(json.dumps({"entries": [row] if os.environ["KIND"] == "qnext" else [], "unreadable": False})); sys.exit()
said = [a[a.index(o) + 1] for o in ("--outcome", "--code") if o in a]
if "--finish-spec" in a:
    said.append("finish by %(by)s owes %(owes)s" % json.load(open(a[a.index("--finish-spec") + 1]))["finish"])
print("WORD " + " ".join(said or ["bare"]), file=sys.stderr)
print("settled: " + ("finish-queued" if "--finish-spec" in a else "parked"))
PY
cat > "$E/afrun" <<'SH'
#!/bin/sh
case " $* " in *' --finish-spec '*) ;; *) echo "WORD LAUNCHED"; exit 0;; esac
printf '{"tip": "%s", "finish": {"by": "%s", "owes": "%s"}}\n' "$(git -C "$1" rev-parse HEAD)" "$5" "$HANDOVER_OWED"
SH
chmod +x "$E/afrun"
cat > "$E/rv.py" <<'PY'
import json, os, sys   # run-vendor's --handover-spec beside the item: a spec for a default run told the item is settled
a = sys.argv
if "--handover-spec" in a:
    if os.environ["KIND"] == "note":
        sys.exit(4)   # a split whose origin did not answer: dispatch judges the reply itself
    if "--settled-on-main" not in a or os.environ["START"] != "default":
        sys.exit(3)
    with open(a[a.index("--handover-spec") + 1], "w") as f:
        json.dump({"finish": {"by": "handed", "owes": "nothing"}}, f)
PY
cat > "$E/vh.py" <<'PY'
def prepare_handover(wt, run, check_origin=None, on_main=False):   # vendorhandover's, asked again without origin
    return None, None, "no launch — " + ("its last reply leaves a note for the owner: x" if on_main else "open for the owner: docs/d.md D1")
PY
settle_case() {   # START HANDED NOW KIND [vendor] -> the end's words to the queue, `restored` where its brief went back
  (
    export CLAUDE_CONFIG_DIR="$E/cfg" NOW=$3 KIND=$4 EB=$eb WT; s=$(mktemp -d "$E/run.XXXXXX")
    WT=$E/plain; [ "$4" != land ] || WT=$E/land
    . "$T/settle-fns.sh"
    # dispatch's python is `-I`, which drops this file's pycache folder: named again, or each case compiles keel four times
    python3() { command python3 -X "pycache_prefix=$PYTHONPYCACHEPREFIX" "$@"; }
    mode=$1; mode_own=$1; handed=$2; mode_torn=0; yolo=0; [ "$1" != yolo ] || yolo=1
    wt=$WT; repo=$WT; branch=$eb; sid=s-$4; state=$s/state.json; cp "$E/$4.state" "$state"
    [ "$4" != next ] || : > "$state.next"
    here=$(cd "$B/.." && pwd); AF=$E/af.py; Q=$E/q.py; AFRUN=$E/afrun; p_keel=$(cd "$B/../../keel/bin" && pwd)/keel
    dforge=""; self_host=h; who=Owner; p_gate=""; p_review=""; fix_round=0; rc=0; start=0; probe=0; fromq=x; claim_lost=0
    qctx=(--host h)   # never empty in dispatch; an empty one under `set -u` dies on macOS's bash 3.2
    ho_judged=0; ho_spec_defer=0; ho_declined=0; ho_m=""; ho_rule=""; ho_by=""; end_asked=0; end_on_main=0; end_fail=""
    requeued_end() { return 1; }; lease_lost_end() { return 1; }; forced_pin() { return 1; }; queue_on() { return 0; }
    jobs() { [ "$KIND" != sched ] || echo "/jobs/next.plist"; }
    _stale_salvage() { :; }; _restore_ask_brief() { echo "WORD restored" >> "$s/out"; return 3; }
    if [ -n "${5:-}" ]; then   # a vendor build's end: run-vendor and its hand-over judge stood in ($E/rv.py, $E/vh.py)
      mkdir -p "$s/here/bin"; ln -s "$here"/bin/* "$s/here/bin/"; ln -s "$here/lib" "$s/here/lib"
      rm "$s/here/bin/run-vendor" "$s/here/bin/vendorhandover.py"
      ln -s "$E/rv.py" "$s/here/bin/run-vendor"; ln -s "$E/vh.py" "$s/here/bin/vendorhandover.py"
      here=$s/here; vendor_cli=codex; export START=$1; vrc=0; end=clean; [ "$4" != held ] || { vrc=1; end=held; }
      python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d.update(mode="vendor", outcome=sys.argv[3], tip=sys.argv[2]); json.dump(d, open(sys.argv[1], "w"))' \
        "$state" "$(git -C "$wt" rev-parse HEAD)" "$end"
    fi
    { queue_ended "${5:-}"; [ -n "${5:-}" ] || yolo_launch "$rc"; } >> "$s/out" 2>&1
    sed -n 's/^WORD //p' "$s/out" | paste -s -d, -
  )
}
settle_row() {   # LABEL START HANDED NOW: `<kind>=<words>` for each ending, run at once
  local kind; mkdir -p "$E/row"
  for kind in $end_kinds; do settle_case "$2" "$3" "$4" "$kind" > "$E/row/$kind" 2>&1 & done; wait
  row=""; for kind in $end_kinds; do row="$row$kind=$(cat "$E/row/$kind"); "; done
}
fails=0
row_is() {   # LABEL WANT START HANDED NOW
  settle_row "$1" "$3" "$4" "$5"
  if [ "$row" = "$2" ]; then echo "  ok   $1"; else echo "  FAIL $1: $row"; fails=$((fails + 1)); fi
}
ask="restored,built ask"; asked="restored,asked ask"; fin="built finish by handed owes docs/plan.md S1"; no="built no-handover"
no_l="built launch-declined"
as_main="built=$ask; hand=$ask; stamp=$asked; land=$asked; next=$asked; qnext=$asked; sched=$ask; queued=$ask; "
echo "  a build's end beside an item main's reply settled (built, hand-over, stamp, landing question, next step by its marker and by the queue's row, scheduled, queue unread)"
row_is "a handed default run still default hands over, as with no such item" \
  "built=$fin; hand=$fin; stamp=$fin; land=$fin; next=$no_l; qnext=$no_l; sched=$no_l; queued=$no_l; " default 1 default
for start in ask default; do
  row_is "an unhanded $start run still $start asks nothing but its landing question" \
    "built=$no; hand=$no; stamp=$no; land=$asked; next=built; qnext=$no; sched=built; queued=$no; " $start 0 $start
done
off_is() { row_is "$1: every ending asks, as on main, and none launches" "$as_main" "$2" "$3" "$4"; }   # LABEL START HANDED NOW
off_is "a handed default run raised to dnd" default 1 dnd
off_is "an unhanded one raised to yolo" default 0 yolo
off_is "an ask run raised to yolo" ask 0 yolo
off_is "an ask run raised to default" ask 0 default
off_is "a handed default run lowered to ask" default 1 ask
off_is "an unhanded one lowered to ask" default 0 ask
off_is "a run started dnd" dnd 0 dnd
off_is "a run started yolo" yolo 0 yolo
off_is "a handed run whose mode does not read" default 1 unreadable
off_is "an ask run whose landing read fails" ask 0 failed
echo "  a vendor build's end beside the same item (S5)"
vend_is() {   # LABEL WANT KIND START:NOW…: each one's words, run at once
  local label=$1 want=$2 kind=$3 p got bad=""; shift 3; mkdir -p "$E/vend"
  for p in "$@"; do settle_case "${p%:*}" 0 "${p#*:}" "$kind" vendor > "$E/vend/$p" 2>&1 & done; wait
  for p in "$@"; do got=$(cat "$E/vend/$p"); [ "$got" = "$want" ] || bad="$bad $p=$got"; done
  if [ -z "$bad" ]; then echo "  ok   $label"; else echo "  FAIL $label:$bad"; fails=$((fails + 1)); fi
}
vend_is "a default one still default writes its finish spec" "built finish by handed owes nothing" built default:default
vend_is "an ask one still ask settles built, no code" "built" built ask:ask
vend_is "one whose mode changed, does not read or was dnd or yolo asks, as on main" "$ask" built \
  default:dnd default:yolo default:ask ask:default dnd:dnd yolo:yolo default:unreadable default:failed
vend_is "a hold, which exits 1, sends no word of its own" "bare" held default:default
vend_is "a note judged again without origin reads the item settled too" "built launch-declined" note default:default
vend_is "  and open where the mode changed" "$ask" note default:dnd
# run_vendor's own --handover line, after the end's word: it carries the flag queue_ended left, none where it is 0
{ echo 'vend_line() {'; sed -n '/^run_vendor() {$/,/^}$/p' "$B/dispatch" | grep -E '^  local som=|--handover$'; echo '}'; } > "$T/vend-line.sh"
got=$(for end_on_main in 1 0; do (here=h; wt=w; vendor_cli=codex; state=s
  lease_lost_end() { return 1; }; python3() { echo "$*"; }; . "$T/vend-line.sh"; vend_line); done | paste -s -d, -)
want="h/bin/run-vendor w --cli codex --record s"
if [ "$got" = "$want --settled-on-main --handover,$want --handover" ]; then echo "  ok   the hand-over after the end's word carries the flag"
else echo "  FAIL the hand-over's flag: $got"; fails=$((fails + 1)); fi
[ $fails = 0 ] || { echo "handover: $fails FAILED"; exit 1; }
