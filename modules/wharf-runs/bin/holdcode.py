"""A vendor hold's code, cause and wake (S2 of docs/park-prevention-2026-12-06.md, R5, R6, R8, R16).

Every held, capped or spent vendor end carries one code of a closed table, and each code's row says what follows it:

    merge       a merge of main its builder could not settle      remedy (S3): one Claude run, then its arm
    sandbox     the builder's sandbox could not commit or check   remedy (S3), from its snapshot
    scope-word  a verdict held a confidential scope's name        no vendor turn: S3's pre-flight falls a branch whose
                                                                  name holds one back to Claude; a hold that still
                                                                  arises is the owner's
    ci          CI gave no verdict inside the build's wait        wake `ci`: a sweep reads the tip's CI and queues it again
    cap         the review loop hit its round cap                 vendor-cap-park's fix round, then the owner
    ask         the builder asked a person (a D-item, a relay)    wake `answer`: the owner's or skipper's answer wakes it
    no-commit   a fresh build turn returned with HEAD unchanged   the owner (no retry, no wake; noop-build-split S1);
                                                                  on a branch with its own build, its landing when
                                                                  the hand-over proves it (no-commit-lands);
                or a return that left a carry file it was       the owner alone
                handed uncommitted, or did nothing and
                whose stamp failed (ship-other-project-redo)
    prompt-cap  a review-side prompt passes its CLI's message cap  the owner (no retry: the same text never fits;
                with the brief cut to nothing                     vendorreview.PromptTooLarge, intent-over-cap)
    other       anything else                                     the owner

run-vendor records the code where it ends (`hold_code`, from the exception's class where it has one, else the end's
words); the queue reads that, or classifies the words of an older record the same way. Typed non-`ask` launcher codes
(`merge`, `ci`, `other`, etc.) outrank the end's words (so branch words never override a launcher's typed hold or
safety stop), while the end's words refine generic `said="ask"` or an absent `said` (so a sandbox or merge hold is
never shadowed by `said="ask"`), and a scope word outranks everything.

The sentence a park keeps (`park.why`) is one line of at most 200 characters, scanned as the vendor fence scans a
verdict (a credential shape, a confidential scope's name); one that holds either, or that cannot be judged (the
registry or the scan does not load), is replaced by its code: nothing here writes a scope's name to the fleet ref, a
card or a log (R16).

Since park-wakes-redo S2 the same table describes every park of the queue, whoever wrote it: `describe` reads one park's
row, its cause, the proof that would free it, the next move, who makes it and when its card is owed (its `actor`, never
the right-hand column above, which is settlement's word). It decides nothing:
settlement reads `road` and `wake` of the codes above alone, as before.

Since queue-root-cause S2 it is the tug's table too: `tug_row` gives a park's row, or an unparked state's (STATES), the
ledger word of its next move, who makes it and by when. helm's `bin/tug.py` predicts by it; nothing acts on it.
"""
import re
import sys
from pathlib import Path

CODES = ("merge", "sandbox", "scope-word", "ci", "cap", "ask", "no-commit", "prompt-cap", "other")
# what settlement does with each code (the design's System): `remedy` is S3's remedy run (dispatch-queue's remedy_op),
# `preflight` its pre-flight fallback (run-vendor's branch_fence), so a `scope-word` hold that still arises parks for the owner
ROWS = {
    "merge": {"road": "remedy", "wake": None},
    "sandbox": {"road": "remedy", "wake": None},
    "scope-word": {"road": "preflight", "wake": None},
    "ci": {"road": "wake", "wake": "ci"},
    "cap": {"road": "owner", "wake": None},
    "ask": {"road": "owner", "wake": "answer"},
    "no-commit": {"road": "owner", "wake": None},
    "prompt-cap": {"road": "owner", "wake": None},
    "other": {"road": "owner", "wake": None},
}
# the wakes a sweep proves (R8): a park naming one files no card until it stays unproved past WAKE_BOUND
SWEEP_WAKES = ("ci",)
WAKE_BOUND = 48 * 3600
# a step a wake queued this many times parks on its next hold for a person, with no wake: a CI slower than the build's
# wait every round would otherwise loop build, wait, wake for good (the S2 build review)
WAKE_MAX = 2
WHY_MAX = 200
# park-prevention S3 (R9): the codes whose hold starts one Claude remedy run of the same job, once per job, code and
# main tip; a second hold of the code on that tip, or the remedy run's own hold, parks for the owner
REMEDY = tuple(c for c in CODES if ROWS[c]["road"] == "remedy")
# The road's one switch, on since redo-remedy-flip (2026-12-23): main's merge judge passed S14's ten documented merges and
# failed its ten side-dropping controls, whole and in pieces (docs/queue-no-eat-2026-11-16/s14-build.md, "The re-run at
# activation"). The remedy's own Claude session runs with no writes wall, as every Claude merge run does; the owner took
# the road without one (park-prevention D8-B) and it stays owed. No config or environment override: off is a reviewed
# change to this line, and REMEDY_WAIT is what a launch then says: a step already turned to its remedy is refused with it
# at each claim and parks for a person once its budget is spent.
REMEDY_READY = True
REMEDY_WAIT = "remedies are switched off (holdcode.REMEDY_READY is False)"
REMEDY_PAST = "a remedy takes a hold as it ends: this one was pinned, unpushed or older than the switch"
# run-vendor's pre-flight words for a branch whose own name holds a confidential scope's name (R4): dispatch reads them
# as a fallback to Claude even while a draw stands, since no vendor turn may read that branch
SCOPE_BRANCH = "no vendor turn: the branch's name holds a confidential scope's name"
# the same for a step of another clone's doc, whose note holds that doc whole: %s is why the fence would refuse the turn
SHIP_NOTE = "no vendor turn: the ship note holds %s"

SCOPE_WORD_RE = re.compile(r"holds a confidential scope name")
# first match wins; the census's patterns (docs/park-prevention-2026-12-06/collect.py), ordered so a cause outranks a
# road word: a cap or a CI wait whose text also names a merge is that cap or wait. The CI wait is the launcher's own
# opening, never a builder's quoted words; a builder's held answer ending on its instructed `WAITING FOR <doc> <D-item>`
# line is an ask (the S2 build review)
WORDS = (
    ("cap", re.compile(r"^(?:held: |cap: |no launch — )?(?:build-review round cap|(?:its )?review loop ended cap)")),
    ("ci", re.compile(r"^(?:held: )?PENDING CI")),
    # a redesign is the launcher's own words (`D<n> redesign in <doc>`, `Redesign?`), never a bare word a branch's
    # topic, a worktree or a builder's answer may hold (the S2 build review's round 3); non-ask PENDING_PREFIX
    # (`WAITING FOR SOMETHING`) and IDLE_PREFIX (`WAITING FOR NOTHING`) are excluded as in run-vendor's HOLD_RE
    # the house pending line whose wait names a decision (run-vendor's DECISION_RE, read after the dash) is an ask
    # too: run-vendor's held_by holds it as one (the landing review of S3)
    ("ask", re.compile(r"WAITING FOR\b(?!\s+(?:NOTHING|SOMETHING)\b)|RELAYED TO|\bD\d+ redesign\b|Redesign\?|"
                       r"is answered: a Claude run acts on it|"
                       r"WAITING FOR SOMETHING\s*[—–-]+[^\n]*?(?i:\bD\d+\b|\.md\b|\b(?:owner|owner's|you|your|skipper|"
                       r"human|person)\b)")),
    ("merge", re.compile(r"does not merge cleanly|could not merge main|\bmerge run\b|a merge is already open|"
                         r"unsupported submodule conflict|prepared base kept moving|merge of \S+ conflict|"
                         r"FAILED merge of \S+")),
    # "committed nothing" reads the failures noop-build-split S1 leaves on main's road (a refused continuation, an
    # unreadable resume) and records written before it: a no-commit hold carries its own code
    ("sandbox", re.compile(r"^builder held:|the builder committed nothing|the check could not (?:run|judge)")),
)


_PENDING_WAIT_RE = re.compile(r"WAITING FOR SOMETHING\s*[—–-]+([^\n]*)")
# the one question an end's closing words name: the builder's instructed line, or the launcher's redesign words
_ASK_LINE_RE = re.compile(r"WAITING FOR [`*_]*(\S+?\.md)[`*_]* [`*_]*(D\d+(?:,\s*D\d+)*)[`*_.\s]*$")
# the note the launcher adds after the end's own words (run-vendor's finish, vendorcheckpoint's note_snapshot)
_SNAPSHOT_RE = re.compile(r"; snapshot (?:refs/wip/|unavailable: )")
# run-vendor's hold of a build whose question is answered already: no later answer wakes it
ANSWERED_RE = re.compile(r"is answered: a Claude run acts on it")
# keel's PARK_CUT: its take-in reads a park sentence this long as a cut one, and wakes nothing by it
ASK_WORDS_MAX = 195
_ASK_REDESIGN_RE = re.compile(r"^(?:held: )?(D\d+) redesign in [`*_]*(\S+?\.md)\b")


def _owner_name() -> str:
    """The configured owner's name (regatta/owner), "" where none is or the core does not load."""
    try:
        import common   # the caller's core, already on the path (dispatch-queue, run-vendor)
        return (getattr(common, "OWNER_NAME", "") or "").strip().replace("’", "'")
    except Exception:   # noqa: BLE001  # cq: broad-except a core that does not load names nobody
        return ""


def _names_owner(text):
    """Whether a pending line's wait names the owner by regatta/owner's name, as run-vendor's names_owner reads it."""
    name = _owner_name()
    return bool(name) and any(re.search(r"(?i)\b%s\b" % re.escape(name), m.group(1).replace("’", "'"))
                              for m in _PENDING_WAIT_RE.finditer(text))


def ask_words(words):
    """An ask park's sentence in the form keel's take-in wakes (`open for the owner: <doc>.md D<n>`, PARK_OPEN_RE),
    where the end's WORDS name the one question they wait on, else "". WORDS are the end's whole reason, never a park's
    cut sentence: a cut loses the closing line, or leaves another question's id (`D12` as `D1`). The launcher's snapshot
    note is no word of the end's. A sentence keel would read as cut, or park_why withhold, is "" for the same reason."""
    text = _SNAPSHOT_RE.split(str(words or ""), maxsplit=1)[0].strip()
    m = _ASK_LINE_RE.search(text)
    if m:
        doc, ids = m.groups()
    else:
        m = _ASK_REDESIGN_RE.match(text)
        if not m:
            return ""
        ids, doc = m.groups()
    said = "open for the owner: %s %s" % (doc, ids)
    return said if len(said) < ASK_WORDS_MAX and park_why(said, "") == said else ""


def code_of(outcome, words, said=None):
    """The table's code for a vendor end of OUTCOME (`held`, `cap`, `failed`) whose end words are WORDS. SAID is the
    code its launcher recorded (`hold_code`); one off the table is no word. Typed launcher codes (`merge`, `ci`,
    `other`, etc.) outrank text so branch words never override them, while explicit words refine generic `said="ask"`
    or absent SAID and a scope word outranks everything. Never raises; `other` when nothing reads."""
    text = str(words or "")
    if said == "no-commit":
        text = text.partition("; answer: ")[0]   # quoted builder text is evidence, never classification
    if SCOPE_WORD_RE.search(text):
        return "scope-word"
    text = _SNAPSHOT_RE.split(text, maxsplit=1)[0]   # the launcher's note names the branch: no word of the end's
    if outcome == "cap":
        return "cap"
    if said in CODES and said != "ask":
        return said
    if said == "ask" and _names_owner(text):
        return "ask"
    for code, rx in WORDS:
        if rx.search(text):
            return code
    if said in CODES:
        return said
    return "other"


def wake_of(code):
    """The wake a vendor hold's settle writes; a code off CODES (another launcher's, below) reads as `other`."""
    return ROWS[code if code in CODES else "other"]["wake"]


# park-wakes-redo S2 (R1): every other park's row, and what describes each one beside its `road` and `wake`:
#   kind      the plan's park kind 1-9, 0 for an owner's park or one an existing wake holds
#   actor     who makes the next move: owner, skipper, sweep, lander, or launcher (run-vendor's remedy road)
#   handler   the function that makes it today (dispatch-queue's, autofinish-run's for a lander road, or redrive.py's
#             ask_skipper, brief_wakes, transient_wake and policy_turn), "" until its step lands: nothing may act on a row that names none
#   cause, proof, move   what stopped it, what shows that gone, what follows then
#   deadline  seconds from the park to its card (R13): 0 at once, None never (D4-C: built work is shown, not carded).
#             Main's own earlier cards stand until S8
#   on        the entry kind the code is read on (`finish`, `build`), "" for any: a build's `failed` is no finish stop
OVERDUE = 48 * 3600
BRIEF_TTL = 14 * 86400   # R9: a missing brief's park may settle superseded past it (its row's `expires`)
OWNER, SKIPPER, SWEEP_ACT, LANDER, LAUNCHER = ACTORS = ("owner", "skipper", "sweep", "lander", "launcher")
_NO_PROOF = "none a machine can read"
_REDO = "offer the scope's skipper a redo from main, with the evidence"
_ANSWER = "the owner's answer, committed"
_RELAND = "offer the scope's skipper its landing again, with the evidence, never a rebuild"   # _REDO on a finish
_READ = "read its branch first: a finished build there wants its landing. With none, " + _REDO
_AGAIN = "offer the scope's skipper a put of the same step, once a host can take it: nothing in the step failed"
_REDOS = (_REDO, _READ, _AGAIN)
ASK_HANDLER = "ask_skipper"   # redrive.py's: the skipper's rows are asked about, and nothing else moves them (S7)


def _add(codes: str, kind: int, actor: str, cause: str, proof: str, move: str, handler: str = "",
         wake: "str | None" = None, deadline: "int | None" = OVERDUE, on: str = "", **more: object) -> None:
    for code in codes.split("|"):
        ROWS.setdefault(code, {"road": "queue", "wake": wake}).update(
            dict(more, kind=kind, actor=actor, cause=cause, proof=proof, move=move, handler=handler,
                 deadline=0 if actor == OWNER and deadline == OVERDUE else deadline, on=on))


# the vendor's codes: settlement's `road` and `wake` stay as written above
_add("merge", 2, LAUNCHER, "main did not merge into the vendor's branch", "an enabled remedy unspent on this main tip",
     "one Claude remedy run, then its drawn arm", handler="remedy_turn")
_add("sandbox", 4, LAUNCHER, "the builder's sandbox could not commit or check", "an enabled remedy and a pushed snapshot",
     "one Claude remedy run from its snapshot, then its drawn arm", handler="remedy_turn")
_add("scope-word", 4, SWEEP_ACT, "a verdict held a confidential scope's name",
     "a Claude host that can claim it under the same pin", "one Claude turn", handler="policy_turn")
_add("ci", 0, SWEEP_ACT, "CI gave no verdict inside the build's wait", "the tip's CI verdict", "the build resumes",
     handler="ci_wake")
_add("cap|cap-review", 0, OWNER, "its review loop hit its cap", _ANSWER, "the owner decides the capped loop")
_add("ask", 0, OWNER, "it asked the owner", _ANSWER, "the answer wakes it")
_add("no-commit", 9, SKIPPER, "a fresh build turn committed nothing", _NO_PROOF, _READ)
_add("prompt-cap", 9, SKIPPER, "a review prompt passes its CLI's message cap, its brief cut to nothing", _NO_PROOF, _READ)
_add("other", 9, SKIPPER, "a vendor hold no code names", _NO_PROOF, _REDO)
# `other`'s two causes only its launcher's words tell (_own_words)
_add("transient", 3, SWEEP_ACT, "a service failed under it", "a fresh good read of the same service", "the same step again",
     handler="transient_wake")
_add("policy", 4, SWEEP_ACT, "the vendor's checkpoint refused git's hooks or config",
     "a Claude host that can claim it under the same pin", "one Claude turn", handler="policy_turn")
# finish stops: code = the run's gate, else its outcome (dispatch-queue's finish_result)
_FINISH = {"wake": "lander", "on": "finish"}
_STOP, _RESTART = "the park's host puts the landing by the road `stop`", "its one restart on this tip"
_add("G1", 1, SWEEP_ACT, "its check was red", "a newer passing verdict of that check on this head", _STOP, **_FINISH)
_add("G1r", 1, SWEEP_ACT, "its review stopped it", "clean review coverage of this head", _STOP, **_FINISH)
_add("G4", 1, SWEEP_ACT, "open items stood in its docs", "every open item stands by its deadline",
     "the park's host puts the landing by the road `stand`", **_FINISH)
_add("no-landing", 1, SWEEP_ACT, "its run was interrupted before it landed", "the interruption cleared", _STOP,
     **_FINISH)
_add("nothing-to-land", 1, SWEEP_ACT, "it found nothing to land", "an unlanded change against current main", _STOP,
     **_FINISH)
_add("G11|failed|died", 1, SWEEP_ACT, "its launch stopped or its run died", "a clean dry merge of the two tips",
     _RESTART, **_FINISH)
_add("workflow-scope", 1, SWEEP_ACT, "GitHub refused its push: the host's token lacks the workflow scope",
     "that credential's proved right to push workflows", _RESTART, **_FINISH)
for _finish_row in ("G1", "G1r", "G4", "no-landing", "nothing-to-land", "G11", "failed", "died", "workflow-scope"):
    ROWS[_finish_row]["handler"] = "land_put_step"
_add("main-red", 6, LANDER, "main was red under its landing", "main green again", "the lander's main-red road",
     handler="road_main_red", **_FINISH)
_add("G0|G2|G3|G5|G6|G7|G8|G9|G10|error", 1, SWEEP_ACT,
     "a lock, another session, GitHub or a step of its wrap-up or curation stopped its landing", "that cause gone",
     _RESTART + ", never a rebuild", **_FINISH)
_add("stop|stopped", 1, SWEEP_ACT, "its last line names no known gate", "what that line names, gone", _RESTART + ", never a rebuild",
     **_FINISH)
_add("landing-timeout|landing-stopped", 9, SKIPPER, "its landing waited 48 hours with no merge proof",
     "its pull request merged, which the sweep still reads", _RELAND + ", if that pull request is no longer open", **_FINISH)
_add("pr-dirty", 1, LANDER, "its pull request conflicts with main",
     "that ready pull request still conflicting at this head, main moved since", "the lander's refinish road",
     handler="road_refinish", **_FINISH)
_add("pr-closed", 1, SWEEP_ACT, "its pull request closed unmerged", "the closed pull request at this tip",
     "it settles superseded", **_FINISH)
_add("landing-proof-missing", 9, SKIPPER, "it said launched and recorded no pull request and head", _NO_PROOF, _REDO,
     **_FINISH)
_add("held|unheld", 0, OWNER, "its pull request waits for the owner", "the owner's word on it",
     "the owner lands or drops it", **_FINISH)
_add("finish-pending|ended", 1, SWEEP_ACT, "its run ended and no outcome has come", "the finish's own outcome word",
     "the outcome settles it", handler="finish_result", wake="finished", on="finish")
# S4's hand-backs (dispatch-queue's HANDBACK_WAKES)
for _code, _wake, _cause, _proof in (
        ("stuck-key", "lander-reset", "its lander key is stuck past the lander's caps", "the key is reset"),
        ("pr-held", "hold-gone", "another lander road holds its pull request", "that hold lifted or ended"),
        ("hold-no-record", "label-gone", "its pull request carries a hold with no record", "the label is off"),
        ("tip-held", "tip-moved", "a refusal no wait fixes holds this tip", "origin's branch off this tip")):
    _add(_code, 0, SWEEP_ACT, _cause, _proof, "it settles superseded" if _code == "tip-held" else "the same landing again",
         handler="handback_woken", wake=_wake, on="finish")
# the answers' two, a build's as well as a landing's (answer-road-redo S8)
_add("store-unread", 0, SWEEP_ACT, "the answer store did not read where it started",
     "a host that may run it reads the answer store", "the same step again", handler="handback_woken", wake="store-reads")
_add("apply-retry", 0, SWEEP_ACT, "a stored answer did not apply yet",
     "the answer store and each waiting answer's doc history read", "the same step again", handler="handback_woken",
     wake="store-reads")
# built work, and what looks like it
_add("land|no-handover", 7, LANDER, "its landing is not put yet", "the build proved on origin, landings on at its host",
     "the lander puts its landing", handler="land_put_step", wake="lander-put", deadline=None, on="build")
_add("vendor-clean", 7, OWNER, "a vendor's clean end, whose landing no lander puts", "its landing", "a person lands it",
     wake="landed", deadline=None, on="build")
_add("built-declined", 7, OWNER, "its hand-over declined built work", "its landing", "a person lands it", wake="landed",
     deadline=None, on="build")
_add("launch-declined|land-ended", 0, OWNER, "its end was declined or proved nothing built", "a person's put",
     "a person lands it or runs it again", wake="landed", on="build")
# builds and dispatch's refusals
_add("merge-conflict", 2, SWEEP_ACT, "main did not merge at its start", "a clean dry merge of a new pair of tips",
     "the same step again", handler="base_wakes", wake="merge-conflict", on="build")
_add("no-brief", 5, SWEEP_ACT, "origin's branch held no brief", "its brief on origin's tip", "the build starts",
     handler="brief_wakes", expires=BRIEF_TTL, on="build")
_add("review-held", 6, SWEEP_ACT, "its review loop ended held", "its red check matched on main, then main green",
     "the build again, every gate run", on="build")
_add("review-stopped", 9, SKIPPER, "its review loop never closed", _NO_PROOF, _READ, on="build")
_add("round-ref-unread", 3, SWEEP_ACT, "its round ref could not be read", "that ref reads and holds no armed hit",
     "the hand-over asked again", on="build")
_add("review-transient", 6, LANDER, "its review loop ended held by a fault nobody decides", "the held build's own record",
     "the lander's done road", handler="road_done", on="build")
_add("after", 8, SKIPPER, "the branch it waits on ended unlanded", "that branch landed", _REDO + ", its dependency kept")
_add("relayed|waiting|person", 0, OWNER, "it stopped for a person", _ANSWER, "the owner's answer or put")
_add("merge-left|branch-gone|head moved", 0, OWNER, "its branch or worktree is in a state only a person settles",
     "a person's word", "the owner settles it, then a put")
_add("unproved|review-unread", 9, SKIPPER, "its build's end could not be proved", _NO_PROOF, _READ)
_add("never-started|reservation expired|unclaimed", 9, SKIPPER, "no host started it", _NO_PROOF, _AGAIN)
_add("retired", 9, SKIPPER, "its step was on a retired host's disk", _NO_PROOF, _REDO)
_add("refused-for-good|refused for good|no-branch|queue-refused|principal|vendor-preflight", 9, SKIPPER,
     "it cannot run as put", _NO_PROOF, _REDO)
_add("no-host|max-depth", 9, SKIPPER, "it cannot run as put", _NO_PROOF, _AGAIN)
_add("work-unreadable", 9, SKIPPER, "its work record does not read: the brief's Work: line, or the one its entry carries",
     _NO_PROOF, _REDO)
_add("budget", 9, SKIPPER, "its step's attempts are spent", _NO_PROOF, _REDO)
_add("remedy-spent", 9, SKIPPER, "its one Claude remedy ran and it holds again", _NO_PROOF, _REDO)
_add("wake-spent", 9, SKIPPER, "no wake of its cause is left to this step", _NO_PROOF, _REDO)
_add("unclassified", 9, SKIPPER, "a machine failure no row names", _NO_PROOF, _REDO)
# queue-root-cause S2: the build ends of its pilot table (draft-probes/pilot_table.py) no row above named
_add("build-died|cut", 3, SWEEP_ACT, "its run died or was cut before it ended", "its branch as that run left it",
     "the build goes on from its branch", on="build")
_add("host|worktree|start-merge-run|vendor-for-now", 3, SWEEP_ACT, "its host could not run it", "another host that can claim it",
     "the same step again, that host left out", on="build")
_add("diverged", 3, SWEEP_ACT, "its worktree and origin's branch hold different work", "the local copy kept on a backup ref",
     "the same step again from origin's tip", on="build")
_add("pending", 0, SWEEP_ACT, "its check gave no verdict inside the run's wait", "the tip's CI verdict", "the same step again")
_add("cap fix-round", 0, SWEEP_ACT, "its review loop hit its cap with a fix round owed", "that round's brief on the branch",
     "one fix round, then the review again", on="build")
_add("built|handed", 7, LANDER, "its landing is not put yet", "the build proved on origin", "its landing is put", wake="landed",
     deadline=None, on="build")
_add("landed", 0, SWEEP_ACT, "its work is on main", "landed.py's proof", "that proof settles it")
_BUILD_ENDS = {"died": "build-died", "failed": "build-died"}   # a build's end under a code whose row is a finish's
_ENDED = ("build-died", "cut", "host", "worktree", "start-merge-run", "vendor-for-now", "diverged", "pending", "cap fix-round",
          "landed")
_TAKEN = ("built", "handed")   # their park is a `person` one by class, and its landing takes it all the same
_NO_START = ("never-started", "reservation expired")   # ends the budget counts though nothing of the step ran
for _name, _row in ROWS.items():
    if _row["actor"] == SKIPPER:
        _row["handler"] = ASK_HANDLER

# queue-root-cause S2: the tug's columns on every row, and a row for each state no park describes. The tug derives these
# each pass and, dry, only logs them; until its takeover (S6, S7) each move is still its row's `actor`'s.
#   word    what the queue's ledger shows when the move is made (helm's tug_score.MOVES), "" for the kind's own (a build
#           resumes, a finish's landing is put again), None where the move is the run's own or a wait: never predicted
#   mover   who makes it: the tug itself, or whom it waits on
#   bound   seconds from the state's start to that ledger line
#   says    the tug's own sentence, where the row's `move` speaks of another road than its word
# The words and the machine's 2 hours were read off the moves log of 2026-12-10..24, what followed each park.
TUG, RUN, HOST, GITHUB, BEFORE = "tug", "run", "host", "github", "predecessor"
MOVE_BOUND, CHECK_BOUND, MAIN_BOUND, RUN_BOUND = 2 * 3600, 90 * 60, 24 * 3600, 24 * 3600
for _row in ROWS.values():
    _who = _row["actor"] if _row["actor"] in (OWNER, SKIPPER) else TUG
    _row.update(word="", mover=_who, bound=MOVE_BOUND if _who == TUG else OVERDUE)
for _codes, _word in (
        ("land|no-handover|vendor-clean|built-declined|launch-declined|land-ended|built|handed|review-transient|round-ref-unread", "land"),
        ("G1r", "build"),   # its fix round is a build's put over the finish
        ("landed|nothing-to-land|pr-closed|tip-held|landing-proof-missing|branch-gone", "prove"),
        ("stuck-key|pr-held|hold-no-record|store-unread|apply-retry", "resume"),   # the hand-back's own wake unparks it, no put
        ("head moved", "cancel"), ("finish-pending|ended", None)):
    for _code in _codes.split("|"):
        ROWS[_code]["word"] = _word
for _code in ("nothing-to-land", "landing-proof-missing", "branch-gone"):
    ROWS[_code]["says"] = "landed.py's proof settles it"
for _codes, _bound in (("ci|pending", CHECK_BOUND), ("main-red|review-held", MAIN_BOUND)):
    for _code in _codes.split("|"):
        ROWS[_code]["bound"] = _bound
STATES = {name: {"word": word, "mover": mover, "bound": bound, "move": move} for name, word, mover, bound, move in (
    ("queued", "claim", HOST, MOVE_BOUND, "a host with room claims it"),
    ("waits", None, BEFORE, OVERDUE, "the branch it waits on lands"),
    ("room", None, HOST, OVERDUE, "the hold on it lifts, then a host claims it"),
    ("diverged work", None, OWNER, OVERDUE, "a person settles its two copies, then a put"),
    ("redraw", None, TUG, MOVE_BOUND, "the sweep that judges it draws its arm again"),
    ("migrating", None, OWNER, OVERDUE, "a person's put, or its wake, clears the job parked in its scope's store"),
    ("claimed", None, HOST, 30 * 60, "its run starts"),
    ("expired", "requeue", TUG, MOVE_BOUND, "its reservation is freed and it is queued again"),
    ("running", None, RUN, RUN_BOUND, "its run ends"),
    ("dead", "requeue", TUG, MOVE_BOUND, "its dead run is buried and it is queued again"),
    ("dead-landing", "land", TUG, MOVE_BOUND, "its dead run is buried and its landing put again"),
    ("ending", None, RUN, MOVE_BOUND, "its run's outcome settles it"),
    ("landing", "prove", GITHUB, CHECK_BOUND, "GitHub merges it on green, and that merge settles it"),
    ("merged", "prove", TUG, MOVE_BOUND, "its merge settles it"),
    ("red", "land", TUG, MOVE_BOUND, "its red is read against main's, then its landing goes again with the output"),
    ("stuck", "park", TUG, MOVE_BOUND, "its closed or conflicting pull request ends this landing"),
    ("answered", "", TUG, MOVE_BOUND, "its answer wakes it"),
    ("moving", None, HOST, MOVE_BOUND, "its migration ends"))}


def tug_row(name: str, finish: bool = False, park: "dict | None" = None) -> dict:
    """The tug's word, mover, bound and move for NAME, a row of STATES or ROWS (`unclassified` for neither, so no step is
    without one), its "" resolved. PARK is the park as `describe` read it, its `actor`, `move` and `wake`: an answer's wake
    unparks either kind, another actor than the row's takes the move and its bound, and one that owes no move has no word."""
    row, park = STATES.get(name) or ROWS.get(name) or ROWS["unclassified"], park or {}
    out = {"word": row["word"], "mover": row["mover"], "bound": row["bound"], "move": row.get("says") or park.get("move") or row["move"]}
    if out["word"] == "":
        out["word"] = "land" if finish and park.get("wake") != "answer" and name != "answered" else "resume"
    who = None if not park.get("actor") else park["actor"] if park["actor"] in (OWNER, SKIPPER) else TUG
    if who and who != out["mover"]:
        out.update(mover=who, bound=MOVE_BOUND if who == TUG else OVERDUE)
    return dict(out, word=None) if out["move"].startswith("none is owed") else out


# what the queue wrote before the closed table (park-prevention S2): its code is read from the end's words
_LEGACY = {"vendor held": "held", "vendor-held": "held", "vendor cap": "cap", "vendor failed": "failed",
           "vendor-failed": "failed", "vendor-ci-pending": "pending"}
_TRANSIENT_RE = re.compile(r"\bHTTP(?: error)? 5\d\d\b|\b(?:routing|verdict) (?:is )?unavailable\b|\bstale pre-?flight\b|"
                           r"pre-?flight changed since it passed", re.I)
# the checkpoint's refusal and agybuild's of the same (vendorcheckpoint.TAINT_WORDS has the closed list)
_POLICY_RE = re.compile(r"\bvendor checkpoint\b.*\b(?:hooks|git's trusted files)\b|the git dir's config or hooks\b", re.I)
_OWNER_RE = re.compile(r"open for the owner: |\bCap park\b|\bD\d+ open\b|" + dict(WORDS)["ask"].pattern)
# dispatch's refusal of a pin whose question the owner answered: nobody waits for that answer
_ANSWERED_BY_RE = re.compile(r"answered by the owner: |answers wait for this branch\b")
_OPEN_RE = re.compile(r"open for the owner: ")
_REFUSALS = ("refused-for-good", "refused for good", "vendor-preflight")
# the opening of each of keel's holds (`keel held`, exit 3), dispatch's own or shipqueue.no_pick's for a step of another
# repo's doc, and keel's own words after it, which say what releases the step: a new answer (or a design pass), a judged
# reading of the answer, or a split's design pass alone
_HOLD_RE = re.compile(r"(?:a step|\S+ S\d+ is) held on an answer that picks no listed option")
_NO_PICK_RE = re.compile(r"its answer picks no listed option")
_CONDITION_RE = re.compile(r"its letter and condition\b")
_DESIGN_PASS_RE = re.compile(r"waits on a fresh architect's design pass")
# the questions an unproved end's judge names (dispatch's ASK_P, handover.reply_stop's Do-this-now)
_UNPROVED_ASK_RE = re.compile(_OPEN_RE.pattern + r"|its relayed or waiting question |"
                              r"its last reply (?:stops for |hands the owner a Do-this-now step)")
# handover.judge's open list, and the two parts of it that ask nobody (handover._doc_asks): a scaffold nobody filled, and a
# landing question the owner answered with a hold
_OPEN_LIST_RE = re.compile(_OPEN_RE.pattern + r"([^\n]*)")
_BLANK_RE, _HOLD_ANSWER_RE = re.compile(r" \(a scaffold\b"), re.compile(r" \(answered: ")
# a finish's stop on a question it put to the skipper (autofinish-run's ASKED_STOP_RE): that sentence alone, step or none
_ASKED_STOP_RE = re.compile(r"\breview:\s*D\d+(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+)D\d+)*\s+asked of the skipper\b", re.I)
# a pre-flight's hit with no item behind it: no answer of the owner's can free that park
_QUESTION_RE = re.compile(r"a (?:Redesign\? question|Cap park item) stands ")
# words that hand the work to a person, in a held loop's reason or a finish's ⚠ line ("a case about a person" does not)
_HANDS_OVER_RE = re.compile(
    r"\b(?:for|on|to|asks?|asked|needs?) (?:the |a )?(?:owner|person)\b(?!['’]s)|"
    r"\b(?:owner|person) (?:must|should|has to|needs? to|decides?|picks?|lands?|answers?)\b|"
    r"\b(?:owner|person)['’]s (?:call|word|decision|answer|choice|pick|yes)\b|\bis (?:the |a )?(?:owner|person)['’]s\b|"
    r"(?-i:\bD\d+(?:(?:, and|,| and) D\d+)*) (?:is |are |still )*(?:open|unanswered|not answered|waits?|needs?)\b", re.I)
# build-review's gate lines that wait for a person
_REVIEW_OWNER_RE = re.compile(r"hit an armed rule|its review loop ended (?:diverging|asked)\b|" + _HANDS_OVER_RE.pattern, re.I)
# the gate's own opening (build-review's ref_stop_snapshot), never a reason's mention of a round ref
_REF_UNREAD_RE = re.compile(r"the round ref \S+ does not read")
# run-vendor's holds of a worktree no remedy may touch, typed `other` for that: a redo would leave its work behind
_MERGE_LEFT_RE = re.compile(r"a merge (?:run was left alive|is already open) in this worktree|"
                            r"continuation kept in the worktree|a failed continuation could not be undone")
# run-vendor's OwnerStop, a Cap park answered "stop here": the owner's own end, which offers nobody a redo
_OWNER_STOP_RE = re.compile(r"the owner stopped this branch at its build review's cap park\b")
_OWNER_STOPPED = {"cause": "the owner stopped this branch at its cap park", "proof": "a person's put",
                  "move": "none is owed: only the owner's new word starts it again"}
# a vendor's `red`, parked as `other`: its build is pushed, and a redo from main would drop it
_STAYED_RED_RE = re.compile(r"the check stayed red after (?:its )?one fix turn\b")
# dispatch's refusals that name their own way out, by the sentence's opening (the park keeps its `FAILED: ` and 200
# characters) and what is said of each; the pin's last, as any other words of its sentence say more
_REFUSED = tuple((re.compile(r"^(?:FAILED: )?refused for good, " + rx, re.M), dict(zip(("cause", "proof", "move"), said))) for rx, *said in (
    (r"\S+ S\d+ waits on S\d[^\n]*\[from the doc alone: ", "which steps its branch builds could not be told when it started",
     "the cause its line names in brackets, gone", "that cause is cleared (`--clear-picks` for the picks store), then a person's put"),
    (r"\S+ S\d+ waits on S\d", "a step it waits on is not finished in its doc", "that step's `done` line on main",
     "that step is finished or marked there, then a person's put"),
    (r"\S+ S\d+ is stamped ", "its step is stamped on main already", "that stamp", "none is owed: there is nothing to build"),
    (r"a step whose no-pick hold keel could not judge", "keel cannot read its brief's doc", "`keel held` says `not held` for the step (exit 0)",
     "that doc is made to read, then a person's put"),
    (r"\S+ is a vendor landing review round\b", "a vendor's landing review round never runs on Claude", "a person's put",
     "a person's put with --harness codex or agy"),
    (r"(?:its brief )?\S+ is not valid UTF-8|its brief's needs: line ", "its brief does not read", "that brief committed so that it reads",
     "the brief is fixed and committed, then a person's put"),
    (r"\S+:\S+: |\S+ S\d+: keel could not judge", "its step's doc in the other repo does not give it", "that doc, fixed on its main",
     "that doc is fixed on its main, then a person's put"),
    (r"--after \(", "it waits on a branch, and its repo has no remote to land one on", "a person's put",
     "its After: line is dropped or the repo given a remote, then a person's put"),
    (r"no docs/handoff/\S+ on \S+, and its preparation", "its brief is gone and its preparation cannot restore it", "a brief on its branch",
     "read the branch first, it may hold a prepared build: a person restores its brief, then a put"),
    (r"principal tiers run Claude", "a principal tier's build never runs on a vendor", "a person's put",
     "a person's put with no vendor harness"),
    (r"answers that wait for this branch could not be applied", "answers wait that its worktree or their own doc would not take",
     "that fault mended on the host the line names", "a person mends what the line names, then a put"),
    (r"its entry is pinned \(", "its pin names a builder's row no Claude run starts on", "a person's put",
     "a person's put, with no pin to a builder's row")))
# a Claude build's question that names no item (handover.reply_stop's words): no answer road can carry one
_FREE_ASK_RE = re.compile(r"its last reply (?:stops for |stopped waiting\b)(?!.*\bD\d)", re.S)
# what a landing's own pending line waits on, where that is a word of the reader's: an answer, never "the check on your PR"
_YOURS_RE = re.compile(r"(?-i:\bD\d+\b)|\b(?:for|on) you\b|\b(?:your|skipper's) (?:answer|call|word|decision|choice|pick|yes)\b", re.I)
_CLAUDE_ARM_RE = re.compile(r"(?:claude|fable|opus|sonnet|haiku)\b")
_END_PREFIX_RE = re.compile(r"^its vendor build ended \w+: ")   # what an older record's `reason` alone says it by
LAND_TRIES = 3   # dispatch-queue's LAND_PUT_TRIES (a case holds the two equal)
_REVIEW_HELD_RE = re.compile(r"its review loop ended held: (.+)")


def _unquoted(text: object) -> str:
    return re.sub(r'"[^"]*(?:"|$)|`[^`]*(?:`|$)', '""', str(text or ""))


def _own_words(park: dict) -> str:
    """PARK's sentences less what they quote (a builder's answer, a quoted run, the launcher's snapshot note), each on
    its own: a quoted owner or transient word classifies nothing."""
    out = []
    for f in ("reason", "why"):
        text = re.split(r"; answer: |\bbuilder (?:held|blocked):", str(park.get(f) or ""), maxsplit=1)[0]
        out.append(_unquoted(_SNAPSHOT_RE.split(text, maxsplit=1)[0]))
    return "\n".join(out)


# the gates autofinish-run's gate_of guesses from a line's words where it names no step
_GUESSED = ("G0", "G1", "G1r", "G5", "G10", "G11")
_STEP_RE = re.compile(r"\bstep \d+", re.I)


def _hands_over(text: str, rx: "re.Pattern[str]" = _HANDS_OVER_RE) -> bool:
    """Whether TEXT hands the work to a person (RX), the owner's configured name read as "the owner"."""
    name, text = _owner_name(), text.replace("’", "'")
    return bool(rx.search(re.sub(r"(?i)\b%s\b" % re.escape(name), "the owner", text) if name else text))


def _line_asks(e: dict, code: str) -> bool:
    """Whether finish E's last line hands it to a person: read where the line gave CODE by no step it names. A named
    step is its producer's own word, whatever else the line says, bar the one sentence of a review question asked."""
    line = str(e.get("line") or "")
    said = _unquoted(line)
    if code != "G4" and re.search(r"(?:open for|waits for) the owner", said, re.I):   # a G4's items are keel's to judge
        return True
    if code == "G1r" and _ASKED_STOP_RE.search(said):
        return True
    if code not in ("stop", "stopped", "no-landing") and (code not in _GUESSED or _STEP_RE.search(line)):
        return False
    if _PENDING_WAIT_RE.search(said):
        return bool(_YOURS_RE.search(said)) or _hands_over(said)
    return bool(_OWNER_RE.search(said)) or _hands_over(said)


def stop_asks(line: str, code: str) -> bool:
    """Whether a landing's own last LINE, ended at gate CODE, leaves its next move to a person: _line_asks, and, since
    this answers for a restart, any words that do, whatever the gate, though the line names its step, quoted or not."""
    return _line_asks({"line": line}, code) or any(
        _hands_over(said) or any(rx.search(said) for rx in (_ASKED_STOP_RE, _YOURS_RE, _OWNER_RE))
        for said in (line, _unquoted(line)))


def _open_parts(words: str) -> "tuple[bool, bool, bool]":
    """What an unproved end's WORDS ask: whether a question is open, a scaffold is blank, an answered hold stands."""
    asks, blank, held = False, False, False
    for listed in _OPEN_LIST_RE.findall(words):
        for part in listed.split("; "):
            if _BLANK_RE.search(part):
                blank = True
            elif _HOLD_ANSWER_RE.search(part):
                held = True
            elif not part.startswith("and "):   # the judge's next reason, read by its own words below
                asks = True
    return asks or bool(_UNPROVED_ASK_RE.search(_OPEN_LIST_RE.sub(r"\1", words))), blank, held


def _transient_hold(park: dict) -> bool:
    """Whether a `review-held` park is one the lander's done road takes (queue_holds.DONE_TRANSIENT, its one copy)."""
    m = _REVIEW_HELD_RE.fullmatch(" ".join(str(park.get("reason") or "").split()))
    if not m:
        return False
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)   # cq: path-load the sibling reader, as dispatch-queue's done_held_park does
    try:
        import queue_holds
    except (ImportError, SyntaxError, OSError):
        return False   # half a checkout names no transient, as in dispatch-queue's reader
    return bool(queue_holds.DONE_TRANSIENT.fullmatch(m.group(1).strip()))


def _rows_in(e: dict, field: str) -> list:
    """E's list FIELD (its attempts, its remedies), less what is torn."""
    got = e.get(field)
    return [r for r in got if isinstance(r, dict)] if isinstance(got, list) else []


def _review_row(park: dict) -> str:
    """The row of a `review-held` park: dispatch writes the code for every refusal of build-review's gate but a cap."""
    reason = " ".join(str(park.get("reason") or "").split())
    if _transient_hold(park):
        return "review-transient"
    if _REF_UNREAD_RE.match(reason):
        return "round-ref-unread"
    if _hands_over(_own_words(park), _REVIEW_OWNER_RE):
        return "ask"
    held = reason in ("", "review-held") or reason.startswith("its review loop ended held")   # withheld reads as its code
    return "review-held" if held else "review-stopped"


def _answered(words: str) -> bool:
    """Whether a park's own WORDS say the owner answered its question already, and name none still open."""
    return bool(ANSWERED_RE.search(words) or _ANSWERED_BY_RE.search(words)) and not _OPEN_RE.search(words)


def _built_row(e: dict, park: dict, code: str) -> str:
    """The row of a `land`, `no-handover` or `launch-declined` park, as dispatch-queue's shown_built and vendor_end read
    it: a gate's decline (`fixable`) or an end that proved nothing is no built work."""
    last = (_rows_in(e, "history") or [{}])[-1]
    kind, arm = last.get("kind"), str(last.get("arm") or "")
    if park.get("fixable"):
        return "launch-declined"
    if last.get("code") == "vendor clean":
        return "vendor-clean"
    if last.get("outcome") != "built":
        return "launch-declined" if code == "launch-declined" else "land-ended"
    vendors = kind != "build:claude" if kind else bool(arm) and not _CLAUDE_ARM_RE.match(arm)
    if vendors:
        return "vendor-clean"
    return "built-declined" if code == "launch-declined" else code


# park-wakes-redo S10: the services whose failure a launcher's typed stop names and whose recovery a trusted read proves
# (redrive.transient_wake): GitHub's pull requests of the branch, and the owner's routing verdict for the repo.
_TRANSIENTS = ({"kind": "http", "service": "github", "op": "pulls"}, {"kind": "routing", "service": "antigravity"})


def transient_evidence(ev: object, lease: "int | None" = None) -> "dict | None":
    """EV as a park may keep it, stamped with the LEASE of the run it ended where given, or None for anything off the closed
    list. It holds no text, address, repo or host: what is read, and where, is the prover's own."""
    if not isinstance(ev, dict) or {f: v for f, v in ev.items() if f not in ("status", "lease")} not in _TRANSIENTS:
        return None
    status, n = ev.get("status"), ev.get("lease") if lease is None else lease
    if not (type(status) is int and 500 <= status <= 599 if ev["kind"] == "http" else "status" not in ev):
        return None
    if n is not None and type(n) is not int:
        return None
    return dict(ev) if n is None else dict(ev, lease=n)


def ended_code(e: dict) -> str:
    """The code tombstone E's park takes where its finish neither launched nor died: its gate, the code its settle kept, or
    its own lease's last attempt's (one settled before `code` was kept); "" where none says."""
    last = (_rows_in(e, "history") or [{}])[-1]
    n = last.get("n")
    return str(e.get("gate") or e.get("code") or (last.get("code") if type(n) is int and n > 0 and n == e.get("lease_n") else "") or "")


def _ended_park(e: dict, park: dict) -> dict:
    """PARK, what park_of makes of finish E's tombstone, as legacy_finish_op will write it: its code and the end's own words."""
    out = e.get("outcome")
    code = "died" if out == "died" else str(e.get("gate") or "landing-proof-missing") if out in ("launched", "landed") \
        else ended_code(e) or park.get("code")
    return dict(park, code=code, cls=None, reason=e.get("end_why") or park.get("reason"))


def _row_of(e: dict, park: dict) -> str:
    """The name of PARK's row for entry E: the owner's first, then the code's own, then the class's."""
    code, cls, wake = str(park.get("code") or ""), park.get("cls"), park.get("wake")
    on = "finish" if e.get("kind") == "finish" else "build"
    words = _own_words(park)
    if wake == "answer":
        return "relayed" if code == "relayed" else "ask"
    if code == "vendor cap ask":
        return "ask"
    if code in _LEGACY:
        said = park.get("why") or _END_PREFIX_RE.sub("", str(park.get("reason") or ""))
        code = code_of(_LEGACY[code], said, "ci" if code == "vendor-ci-pending" else None)
    if on == "build":
        code = _BUILD_ENDS.get(code, code)
    refused, clear = e.get("wf_refused"), e.get("wf_credential")
    if isinstance(clear, dict) and not clear.get("denied") and not clear.get("reprove") \
            and clear.get("id") not in (e.get("wf_denied") or []) and clear.get("host") == str(park.get("by") or "-").lower():
        refused = None   # that host ran on a cleared credential and stopped for another cause
    if e.get("wf_tip_moved"):
        refused = None   # GitHub refused an earlier tip: a refusal of this one clears the mark (workflow_denied)
    if on == "finish" and code == "G11" and isinstance(refused, list) and str(park.get("by") or "-").lower() in refused:
        return "workflow-scope"
    row = ROWS.get(code)
    if row and row["on"] not in ("", on):
        row = None
    if not row and on == "finish" and e.get("outcome") == "failed" and not e.get("gate"):
        code, row = "failed", ROWS["failed"]   # its start's own fault (`signal`, a host's), no gate of its run
    if code in ("land", "no-handover", "launch-declined") and row:
        return _built_row(e, park, code)
    if row and row["actor"] == OWNER:
        return code
    # the owner's words over any code but one its producer typed for a cause: a G4 stop's items are keel's to judge
    # a refusal waits for the owner only where it names the open item, or any hold of keel's but a split's alone
    asks = dict.fromkeys(_REFUSALS, _OPEN_RE)
    if code in _REFUSALS and _HOLD_RE.search(words) and not _split_hold(words):
        return "ask"
    if code == "unproved":
        opened, blank, held = _open_parts(words)
        return "ask" if opened or (held and not blank) else code
    if (not row or code in ("other", "review-held") + _ENDED + _TAKEN or code in asks) and asks.get(code, _OWNER_RE).search(words):
        return "ask"
    if on == "finish" and _line_asks(e, code):
        return "ask"
    if (not row or code in _ENDED) and cls == "person":
        return "person"
    if code in ("other", "merge") and _MERGE_LEFT_RE.search(words):
        return "merge-left"   # before a spent budget: a redo would leave that worktree's work behind
    if cls == "budget":
        return "budget"   # its attempts are spent, whatever its last one said
    if code == "other" and _OWNER_STOP_RE.search(words):
        return "person"
    if code in ("other",) + _ENDED or not row:
        if _POLICY_RE.search(words):
            return "policy"
        if _TRANSIENT_RE.search(words) or transient_evidence(park.get("transient")) is not None:
            return "transient"
    if not row:
        return "unclassified"
    if code == "review-held":
        return _review_row(park)
    if code in REMEDY:
        ran = [r for r in _rows_in(e, "remedies") if r.get("code") == code]
        return "remedy-spent" if ran and ran[-1].get("outcome") != "queued" else code
    if row["wake"] in SWEEP_WAKES + ("merge-conflict",) and not wake:
        return "wake-spent"
    return code


def _split_hold(words: str) -> bool:
    """Whether a held step's WORDS name a split's design pass alone, no item the owner can answer. A park keeps 200
    characters, so of several holds it may show the first only: the split's move ends on `keel held` for that."""
    return bool(_DESIGN_PASS_RE.search(words)) and not (_NO_PICK_RE.search(words) or _CONDITION_RE.search(words))


def _hold_words(words: str) -> dict:
    """What dispatch's refusal of a held step says, by keel's own words; the hold unnamed where the park's cut lost them."""
    # an answer committed is what each hold stands on, never its proof; nor is no `held:` line, which a doc keel cannot read
    # (exit 4) gives too
    released = "`keel held` says `not held` for the step (exit 0)"
    if _NO_PICK_RE.search(words):
        return {"cause": "the owner's answer picks no listed option", "proof": released,
                "move": "the owner answers the item again (or an architect's design pass revises it), then a person's put"}
    if _CONDITION_RE.search(words):
        return {"cause": "the owner's letter came with a condition nobody has judged yet", "proof": released,
                "move": "the next intake judges it, or the owner gives the letter alone, then a person's put"}
    if _split_hold(words):
        return {"cause": "a split's step owes its design pass", "proof": released,
                "move": "an architect's design pass, then a person's put once `keel held` says `not held`"}
    return {"cause": "its step is held in its doc", "proof": released,
            "move": "read the hold there (`keel held`), then a person's put once it is released"}


def _ask_words(park: dict, words: str) -> dict:
    """What an `ask` or a refusal of PARK says in place of its row's words, {} where the row's own fit."""
    unpinned = ", with no pin to a builder's row"
    if park.get("wake") == "answer":
        if _OWNER_STOP_RE.search(words):   # a Claude run's end on the C: that answer is in, and it wakes nothing
            return _OWNER_STOPPED
        why = str(park.get("why") or "")
        # keel's take-in finds a vendor end's question by these words alone (park_items, build_review_park); every other
        # ask's park has a reason of its own, and its answer comes by another road
        if not _FREE_ASK_RE.match(why) and (not str(park.get("reason") or "").startswith("its vendor build ended ")
                                            or why.startswith("open for ") or "Redesign? " in why):
            return {}
        return {"proof": "a person's put", "move": "the owner answers, then a person's put: no answer wakes this one"}
    if park.get("code") == "unproved" and not _open_parts(words)[0]:   # the owner's word is in: it holds the landing
        return {"cause": "the owner answered its landing question with a hold", "proof": "the owner's new word on it",
                "move": "none is owed while that hold stands: the owner's new word lands it"}
    if _answered(words):
        return {"cause": "its question is answered already", "proof": "the answer in its doc or the store",
                "move": "a person's put%s, starts the Claude run that acts on it" % unpinned}
    if park.get("code") in _REFUSALS and _HOLD_RE.search(words):
        return _hold_words(words)
    if park.get("code") in _REFUSALS and not _OPEN_RE.search(words):
        if _QUESTION_RE.search(words):
            return {"cause": "a question stands on its branch that names no item the owner can answer",
                    "move": "a person's put%s: a Claude run reads it" % unpinned}
        return next((said for rx, said in _REFUSED if rx.search(words)), {})
    return {"move": "the owner answers, then a person's put%s: no answer wakes this one" % (
        unpinned if park.get("code") in _REFUSALS else "")}


def _land_words(put: dict) -> "tuple[dict, str]":
    """What the lander's mark PUT for this park changes in a built row, and why its put cannot run now. The mark's own
    `why` and `wait_why` are never repeated: describe says the table's words alone."""
    n = put["n"] if isinstance(put.get("n"), int) else 0
    # the mark goes out before the landing is judged and gets its answer (`rc`) after, bar a landing that waits in the
    # outbox; `started` is a mark from before queue-root-cause S5, whose put may have taken the work
    if n and ("rc" not in put or put.get("started")):
        last = {"actor": OWNER, "move": "a person lands it, unless the queue shows that put took it"}   # no try comes after
        return last if n >= LAND_TRIES else {}, "a put is under way or left no answer: read the queue before landing it"
    if n >= LAND_TRIES:
        return {"actor": OWNER, "move": "a person lands it"}, "the lander's tries for this park are spent"
    if put.get("waited") and put.get("wait_why"):
        return {}, "the lander waits: its reason is on the entry"
    if n:
        return {}, "the lander's last try put nothing: its reason, where it left one, is on the entry"
    return {}, ""


def asked_of(e: dict) -> dict:
    """What a row says once no machine has a move left for E: its skipper is asked, a build's redo or a finish's landing."""
    return {"actor": SKIPPER, "handler": ASK_HANDLER, "proof": _NO_PROOF, "move": _RELAND if e.get("kind") == "finish" else _REDO}


def _never_ran(e: dict, park: dict) -> bool:
    """Whether E's budget went on starts alone: no end of this step, bar a wait, is one a host ran."""
    since = e["step_since"] if isinstance(e.get("step_since"), int) else 0
    return park.get("code") in _NO_START and all(
        a.get("code") in _NO_START for a in _rows_in(e, "history")
        if a.get("cls") != "wait" and (a["i"] if isinstance(a.get("i"), int) else 0) >= since)


TRIES_SPENT = "the pass's 3 tries of it are spent"   # redrive.TRIES


def describe(e: dict, park: "dict | None", spent: bool = False) -> "dict | None":
    """R1: what is said of entry E's PARK (dispatch-queue's park_of), or, with no PARK, of a queued E whose `after`
    branch the caller proved ended unlanded (None for one with no `after`): its row, `row` its name, `code` and `wake`
    as the park holds them, and `blocked`, why the row's own move cannot run now ("" when nothing known stops it), the
    queue's word alone: a lander tick or autofinish's sweep may still move a finish. SPENT: the pass's own tries for it
    are spent at this commit, so its skipper is offered the move before the pending, finish and breaker rewrites run.
    Read-only, and no proof: a word here only picks which one to ask."""
    if park is None and not e.get("after"):
        return None
    after, park = park is None, park if isinstance(park, dict) else {}
    if not after and e.get("kind") == "finish" and e.get("state") == "ended":
        park = _ended_park(e, park)
    name = "after" if after else _row_of(e, park)
    row = ROWS[name]
    blocked = "" if row["handler"] or row["actor"] == OWNER else "the queue has no handler for it yet"
    if name in REMEDY:   # remedy_turn takes a hold as it ends, never one parked already
        blocked = REMEDY_PAST if REMEDY_READY else REMEDY_WAIT
        if REMEDY_READY:
            row = dict(row, **asked_of(e))
    if name == "budget" and _never_ran(e, park):
        row = dict(row, cause="no host started it, and its step's attempts are spent", move=_AGAIN)
    if name == "other" and _STAYED_RED_RE.search(_own_words(park)):
        row = dict(row, cause="its check stayed red after its one fix turn, its build pushed",
                   move="keep its branch: offer the scope's skipper a fix round on it, never a redo from main")
    if name == "ask" or name in _REFUSALS:
        row = dict(row, **_ask_words(park, _own_words(park)))
    if name == "unproved" and _open_parts(_own_words(park))[1]:
        row = dict(row, cause="its doc holds a scaffold nobody filled", proof="that doc with no blank left",
                   move="the scaffold is filled or dropped on its branch, then a person's put")
    if name == "person" and _OWNER_STOP_RE.search(_own_words(park)):
        row = dict(row, **_OWNER_STOPPED)
    if spent and row["actor"] not in (OWNER, SKIPPER) and row["deadline"] is not None:
        row = dict(row, **asked_of(e))
        if e.get("kind") != "finish" and (name in ("ci", "review-held") or park.get("vendor_built") is True):
            row["move"] = _READ
        blocked = TRIES_SPENT
    if park.get("pending") is True and row["move"] in _REDOS:   # vendor_pending_op's: the next run resumes its work
        row = dict(row, cause="its check gave no verdict after its waits", proof="a person's put",
                   move="a person's put resumes the build, its work kept")
    if e.get("kind") == "finish" and row["move"] in _REDOS:   # its build is done, whatever stopped the landing
        row = dict(row, move=_RELAND)
    if park.get("by_evidence") is True and row["actor"] != OWNER:   # queue_blame's open breaker frees it by itself
        row = dict(row, proof="its host's breaker open: the failed attempts were the host's",
                   move=row["move"] + "; only once that breaker can free it no more, or the job may run twice"
                   if row["actor"] == SKIPPER else "the same step again")
        blocked = (blocked + "; " if blocked and spent else "") + "only that breaker frees it by itself"
    put = e.get("land_put")
    if row["handler"] == "land_put_step" and row["kind"] == 7 and isinstance(put, dict) and put.get("at") == park.get("at"):
        said, blocked = _land_words(put)
        row = dict(row, **said)
    return dict(row, row=name, code=str(park.get("code") or ""), wake=park.get("wake"), blocked=blocked)


def scope_named(name, text):
    """At least what the publish gate holds: a name of 5 or more characters anywhere, a shorter one at a token's
    start, where only a letter before it makes no start, as at the gate (so "ops" never holds "stops"; "acme" still
    holds "acmecorp", and "v2acme" too). vendorlib's verdict fence reads this one rule."""
    n, t = name.casefold(), text.casefold()
    return n in t if len(n) >= 5 else re.search(r"(?<![a-z])" + re.escape(n), t) is not None


_FENCE = []


def _credentials(text):
    """The credential shapes TEXT holds (the core's fence.leave_text, the vendor fence's own scan), or None when that
    scan does not load: no judgement, which the caller reads as a leak."""
    if not _FENCE:
        try:
            import common   # the caller's core, already on the path (dispatch-queue, run-vendor)
            fence = sys.modules.get("fence") or common.load_source("fence", Path(common.__file__).resolve().parent / "fence.py")
            _FENCE.append(fence.leave_text)
        except Exception:   # noqa: BLE001  # cq: broad-except a scan that does not load judges nothing
            _FENCE.append(None)
    scan = _FENCE[0]
    if scan is None:
        return None
    try:
        return scan(text)
    except Exception:   # noqa: BLE001  # cq: broad-except a scan that crashes judges nothing
        return None


def leaks(text, registry=None):
    """Why TEXT may not leave as a park's sentence, or "": a credential shape, a confidential scope's name, or a scan
    that cannot judge (the registry torn, the credential scan missing). REGISTRY is (registry, unreadable), read
    through the core's read_registry when not given."""
    creds = _credentials(text)
    if creds is None:
        return "the credential scan did not load"
    if creds:
        return "a credential shape"
    if registry is None:
        try:
            import common
            registry = common.read_registry()
        except Exception:   # noqa: BLE001  # cq: broad-except a registry that does not read fences everything
            registry = (None, True)
    reg, bad = registry
    if bad:
        return "the scope registry does not read"
    for name, scope in ((reg or {}).get("scopes") or {}).items():
        if isinstance(scope, dict) and scope.get("confidential") is True and name and scope_named(str(name), text):
            return "a confidential scope's name"
    return ""


def branch_scope(branch, registry=None):
    """park-prevention S3 (R4): why BRANCH may not reach a vendor turn, or "": its name holds a confidential scope's name
    (SCOPE_BRANCH), or the registry does not read (a wait, never a turn on an unjudged name). The name is never said."""
    if registry is None:
        try:
            import common
            registry = common.read_registry()
        except Exception:   # noqa: BLE001  # cq: broad-except a registry that does not read judges nothing
            registry = (None, True)
    reg, bad = registry
    if bad:
        return "the scope registry does not read"
    for name, scope in ((reg or {}).get("scopes") or {}).items():
        if isinstance(scope, dict) and scope.get("confidential") is True and name and scope_named(str(name), str(branch or "")):
            return SCOPE_BRANCH
    return ""


def park_why(text, code, limit=WHY_MAX, registry=None):
    """The sentence a park keeps (R6): TEXT on one line, at most LIMIT characters, or CODE when it is empty or holds
    what may not leave (leaks). The scan reads the whole line before the cut, so a name across the cut is caught."""
    one = " ".join(str(text or "").split())
    if not one:
        return str(code or "")
    if leaks(one, registry):
        return str(code or "")
    return one[:limit]
