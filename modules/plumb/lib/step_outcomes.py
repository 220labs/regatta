"""step_outcomes — one outcome a doc step (queue-root-cause S43, R16, G1), from the moves log's own lines.

`outcomes(fence, rows)` takes the moves rows step_capture.load joined, oldest first, one a line. A step is its `cohort`'s
(repo, doc, step), the repo as the fence spells it. No git, no GitHub, no branch name, no time window: the queue puts
the step on each line of its log, and says there when it proved that step's landing.

  first     its earliest `cohort.at`, when it was first put
  merge     merged: into main. not merged. unknown, and `reason` says why: `base`, what it merged into is not known;
            `handed on`, its key or its entry went to another step, whose landing may hold this step's work too; `unseen`,
            its put names a repo its key alone does not tell here, so the fence left the entry's later lines out. A host that
            could not tell it as it captured left them out too, and is not known here: such a step may read `not merged`
  landed    when it merged, `exact` where GitHub's time is known; else a bound, when the queue saw it
  end       where its entry last put stands: the road it ended by (`landed` for a merge into another branch too), `handed
            on`, its state, or `held` where every line of it waits behind other work
  answers   who answered it, each once: `person`, `session`, or `unknown`, a machine's wake that does not say whose answer
            it carried. One that merged with its ask open was answered by nobody the log knows: `unknown` too
  person    the times of a person's moves, less the first put's own

The last two are through the merge. A move that waited in an outbox counts from when it was made (`deferred_at`).
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import Any, NamedTuple, Optional

from step_capture import stamp
from step_report import Fence, Row

Step = tuple[str, str, str]
WHO = ("person", "session", "unknown")
# the park codes, as `trimmed` spells them, that wait for an answer: a vendor's cap question and a message sent on do too
ASKS = ("ask", "vendor-cap-ask", "relayed")
# the ends a count may say; another word is a line's own text, and reads `other`
ENDS = frozenset(("queued", "claimed", "waiting", "running", "transferring", "parked", "relayed", "landing", "done", "ended", "held",
                  "handed on", "landed", "superseded", "cancelled", "transferred"))


class Outcome(NamedTuple):
    first: int
    merge: str
    reason: Optional[str]
    landed: Optional[int]
    exact: bool
    end: Optional[str]
    answers: list[str]
    person: list[int]


class Said(NamedTuple):
    """What an entry's landing said of its merge: `merged` at a time, `elsewhere`, or `base` for not known."""
    word: str
    at: int
    exact: bool


def step_of(fence: Fence, row: Row) -> Optional[Step]:
    """The step ROW is a line of; None where its cohort does not read, or its doc's repo is not known to be ROW's own scope's."""
    cohort, doc = row.line.get("cohort"), fence.doc_row(row)
    if doc is None or doc.repo is None or doc.scope != row.scope or stamp(cohort) is None \
            or not all(isinstance(cohort.get(k), str) and cohort[k] for k in ("doc", "step", "id")):
        return None
    return doc.repo, cohort["doc"], cohort["step"]


def when(line: dict[str, Any]) -> int:
    made = line.get("deferred_at")
    return made if isinstance(made, int) and not isinstance(made, bool) else stamp(line) or 0


def answerer(line: dict[str, Any], actor: Any) -> str:
    """Whose answer LINE, moved by ACTOR, carried: its own word, else a person's who moved it; a machine only carried it."""
    return str(line["answered"]) if line.get("answered") in ("person", "session") else "person" if actor == "person" else "unknown"


def road(line: dict[str, Any]) -> Optional[str]:
    """The road of a departure's proof."""
    proof = line.get("proof")
    return proof.get("road") if isinstance(proof, dict) else None


def landing(line: dict[str, Any]) -> Optional[Said]:
    """What LINE says of its step's landing, None where it says none."""
    said = line.get("landed")   # S42's, `{}` where the proof names no commit
    if not isinstance(said, dict):
        if line.get("move") == "depart" and road(line) == "landed":
            said = line.get("proved")
            if not isinstance(said, dict):
                return Said("base", when(line), False)   # a capture cut before `proved` was kept
        elif (line.get("move") == "word" and line.get("state") == "done" and line.get("road") == "landed") \
                or (line.get("move") == "depart" and line.get("op") == "prove" and line.get("next_id") and not road(line)):
            said = {}   # a host from before S42: the word, and the proof that gave the key to a waiting --next
        else:
            return None
    at = stamp(said)
    if said.get("base") == "?" or (said.get("pr") and at is None and not said.get("base")):   # that pair: a proof from before S42
        return Said("base", when(line), False)
    return Said("elsewhere" if said.get("base") else "merged", when(line) if at is None else at, at is not None)


class _Step:
    """One step's lines. What an entry says is kept by its id: a step may stand on two keys, and a departure, days later, speaks
    of its own entry alone."""

    def __init__(self) -> None:
        self.puts: set[tuple[int, str]] = set()   # each first put its lines name: two hosts' logs may differ
        self.began: dict[Any, Any] = {}   # the operation that first had each entry build this step
        self.said: dict[Any, Said] = {}   # the first word of each entry's landing: its departure only says it again
        self.ends: dict[Any, Optional[str]] = {}
        self.last: Any = None   # the entry last put
        self.blind: dict[Any, bool] = {}   # each entry put: whether its later lines, which name its key alone, are left out here
        self.went: dict[Any, Any] = {}   # each entry that went on: to the entry that took its key, or None where its step changed
        self.asks: dict[Any, int] = {}   # since when each entry waits for an answer
        self.asked: list[tuple[int, int]] = []   # from when to when each earlier one did
        self.answers: dict[Any, tuple[int, str]] = {}   # by operation: a known word stands over `unknown`
        self.person: list[tuple[int, Any]] = []

    def answer(self, line: dict[str, Any]) -> None:
        op, who = line.get("op_id") or line.get("uid"), answerer(line, line.get("actor"))
        if op not in self.answers or who != "unknown":
            self.answers[op] = (when(line), who)

    def close(self, line: dict[str, Any], answered: bool) -> None:
        """LINE ends its entry's wait for an answer, if it had one; ANSWERED where it took the step on."""
        since = self.asks.pop(line.get("id"), None)
        if since is not None:
            self.asked.append((since, when(line)))
            if answered:
                self.answer(line)

    def gone(self, line: dict[str, Any]) -> None:
        """LINE has its entry build another step, or none, from now on."""
        self.close(line, line.get("state") != "parked" and line.get("road") not in ("cancelled", "superseded"))
        if line.get("actor") == "person":
            self.person.append((when(line), line.get("op_id")))
        self.ends[line.get("id")] = "handed on"
        self.went[line.get("id")] = None

    def read(self, line: dict[str, Any], taken: bool) -> None:
        """TAKEN: until this LINE its entry built something else."""
        move, i, state = line.get("move"), line.get("id"), line.get("state")
        self.puts.add((line["cohort"]["at"], line["cohort"]["id"]))
        if move in ("put", "held") or taken or state == "transferring":   # a put over a local fallback's reservation is a `set`
            self.began.setdefault(i, line.get("op_id"))
        if line.get("actor") == "person":
            self.person.append((when(line), line.get("op_id")))
        if move == "held":   # it waits behind a live job, and has moved nothing
            self.ends.setdefault(i, "held")
            return
        said, moved = landing(line), move in ("put", "word", "start")
        if said:   # an ask open at the merge stays open
            self.said.setdefault(i, said)
        elif move == "depart":
            self.close(line, bool(line.get("next_id")))
        elif line.get("park_code") in ASKS or state == "relayed":
            self.asks.setdefault(i, when(line))
        elif moved or line.get("park_code"):   # a cancel is a move, no answer
            self.close(line, state != "parked" and line.get("road") not in ("cancelled", "superseded"))
        if move == "depart":
            self.ends[i] = road(line) or ("landed" if said else "handed on" if line.get("next_id") else self.ends.get(i) or state)
            if self.ends[i] == "handed on":
                self.went.setdefault(i, line.get("next_id"))
            return
        self.went.pop(i, None)
        if line.get("op") == "resume":
            self.answer(line)
        new = self.ends.get(i) in (None, "held", "handed on")
        if move == "put" or new:
            self.last = i
        if moved or new:
            self.ends[i] = line.get("road") or state

    def outcome(self) -> Outcome:
        first, put = min(self.puts)
        own = self.began.get(put) or ""
        merges = sorted((s.at, not s.exact) for s in self.said.values() if s.word == "merged")
        landed = merges[0][0] if merges else None
        end = self.ends[self.last if self.last is not None else next(reversed(self.ends))]
        away = any(n not in self.ends for n in self.went.values())   # an entry of the step itself keeps the work here
        reason = None if merges else "base" if any(s.word == "base" for s in self.said.values()) else "handed on" if away \
            else "unseen" if any(self.blind.values()) else None
        who = {w for op, (at, w) in self.answers.items() if op != own and (landed is None or at <= landed)}
        if landed is not None and (any(a <= landed < b for a, b in self.asked) or any(a <= landed for a in self.asks.values())):
            who.add("unknown")
        return Outcome(first, "merged" if merges else "unknown" if reason else "not merged", reason, landed, bool(merges) and not merges[0][1],
                       end, sorted(who), sorted({at for at, op in self.person if op != own and (landed is None or at <= landed)}))


def outcomes(fence: Fence, rows: Iterable[Row]) -> tuple[dict[Step, Outcome], list[int]]:
    """(each step's outcome, the times of the lines left out: their `cohort` did not read, or is not known to be of their own scope)."""
    steps: dict[Step, _Step] = {}
    out: list[int] = []
    built: dict[Any, Optional[Step]] = {}   # what each entry builds: an answer whose brief names another step changes it in place
    bare: dict[Any, tuple[int, int]] = {}   # each entry whose first line, or last answer, gave no step known here: when logged, and made
    for row in rows:
        line, step = row.line, None
        named = line.get("cohort") is not None or bool(line.get("cohort_out"))
        if named:
            step = step_of(fence, row)
            if step is None:
                out.append(stamp(line) or 0)
        if step is None and line.get("move") != "depart" and (line.get("id") not in built or named and line.get("op") in ("resume", "unpark")):
            bare[line.get("id")] = (stamp(line) or 0, when(line))
        taken = False
        if line.get("move") != "depart" and (named or line.get("op") in ("resume", "unpark")):   # an older host's line may name none
            was = built.get(line.get("id"), step)
            if was != step and was is not None:
                steps[was].gone(line)
            # a step dated by such an entry's first line, or before it, was that line's all along: its host did not say so, or
            # its capture could not place the step. The queue dates it by when the line was logged
            seen, made = bare.get(line.get("id"), (-1, -1))
            taken = was != step and step is not None and line["cohort"]["at"] > made and line["cohort"]["at"] != seen
            built[line.get("id")] = step
        elif line.get("move") != "depart":
            built.setdefault(line.get("id"), None)
        if step is not None:
            it = steps.setdefault(step, _Step())
            if not isinstance(line.get("repo"), str):
                it.blind[line.get("id")] = False
            elif line.get("move") == "put":
                it.blind.setdefault(line.get("id"), not fence.follows(row))
            it.read(line, taken and line.get("op") in ("resume", "unpark"))
    return {k: s.outcome() for k, s in steps.items()}, out


def counts(fence: Fence, rows: Iterable[Row], since: int, until: int) -> dict[str, Any]:
    """The steps first put in [since, until), each read over every row there is, as counts alone."""
    steps, out = outcomes(fence, rows)
    got = [s for s in steps.values() if since <= s.first < until]
    ends = Counter(str(s.end) if s.end in ENDS else "other" for s in got if s.merge == "not merged")
    return {"steps": len(got), "merged": {"exact": sum(s.exact for s in got), "bound": sum(s.merge == "merged" and not s.exact for s in got)},
            "not_merged": dict(sorted(ends.items())), "unknown": {k: sum(s.reason == k for s in got) for k in ("base", "handed on", "unseen")},
            "answers": {k: sum(k in s.answers for s in got) for k in WHO}, "person": sum(bool(s.person) for s in got),
            "cohort": sum(since <= t < until for t in out)}
