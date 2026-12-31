"""refs/regatta/judge: one leased question and its answer between the desk's `ops judge` and a Mac that reads for it
(docs/issue-loop-2026-11-21.md, the S37 replacement contract; S38).

The ref, on the fleet queue's repo, holds one regular blob, judge.json, of one row:

    idle    v, state, last                       last: the id retired last, null before the first
    ask     v, state, id, issue, github_id, updated, at
    taken   the ask, and nonce
    answer  the taken row, and outcome, provider where a turn started, evidence for `fixed` and `gone`

`updated` is the issue's update time as GitHub writes it, `at` the desk's issue time in epoch seconds, and evidence a
full commit hash (`fixed`) or the SHA-256 of the cited path (`gone`). Nothing else fits: no word of the bug, a path, a
symbol, a repo or an error, on the ref or in a commit message.

The desk moves it with `offer` and `retire`, a reader with `take` and `answer`; S43 adds the callers and says who may
call which. Each writes one orphan commit under an exact lease, on a row it judged from a fresh fetch, so a move lost to
another writer is never laid over what that writer left.

A move returns a Result: `ok` is a transition the home confirmed, the one word that lets a caller go on. `lost`, `expired`
and `waiting` are clean stops (code 0) that say what the ref holds now; the row with them may be a later writer's on top
of this call's own. All else raises JudgeError (code 3). `unsure` is a push that may have landed. After any of these the
next pass reads the row before it decides.
"""
from __future__ import annotations

import datetime
import json
import random
import re
import secrets
import subprocess
import time
import uuid
from typing import Any, Callable, NamedTuple, NoReturn, Optional, Union

REF = "refs/regatta/judge"
FILE = "judge.json"
VERSION = 1
ROW_MAX = 1024               # bytes: the longest row is under 400
START_S = 40 * 60            # a take, and the turn's start, come before this age of the ask
POST_S = 60 * 60             # an answer is posted before this one
ACCEPT_S = 120 * 60          # the desk accepts an answer before this one, and retires an unanswered take from it on
SKEW_S = 30                  # an ask issued further ahead of this host's clock than this is a clock fault
TRIES = 4                    # pushes a move makes while the row it judged still stands
PROVIDERS = ("codex", "antigravity")
HEX32, HEX40, HEX64 = (re.compile("[0-9a-f]{%d}" % n) for n in (32, 40, 64))
EVIDENCE = {"fixed": HEX40, "gone": HEX64}
OUTCOMES = ("fixed", "gone", "live", "unsure", "unanswered", "no-start")   # `no-start` alone names no provider
ASK_KEYS = frozenset(("v", "state", "id", "issue", "github_id", "updated", "at"))
BOUNDS = {"issue": (1, 10 ** 9), "github_id": (1, 2 ** 53 - 1), "at": (1_600_000_000, 4_102_444_800)}
UPDATED = re.compile(r"[0-9]{4}(-[0-9]{2}){2}T[0-9]{2}(:[0-9]{2}){2}Z")
Row = dict[str, Any]


class JudgeError(Exception):
    """A pass's exit 3. KIND: config | unread | torn | invalid | clock | refused | unsure | contended."""
    code = 3

    def __init__(self, kind: str, why: str) -> None:
        super().__init__("%s: %s" % (kind, why))
        self.kind = kind


class Result(NamedTuple):
    word: str   # ok | lost | expired | waiting
    sha: str    # the commit ROW is at: the one written on `ok`, else the ref's as this move last read it
    row: Row

    code = 0

    @property
    def ok(self) -> bool:
        return self.word == "ok"


def _hex(v: Any, form: re.Pattern[str]) -> bool:
    return isinstance(v, str) and form.fullmatch(v) is not None


def _updated_ok(v: Any) -> bool:
    if not (isinstance(v, str) and UPDATED.fullmatch(v)):
        return False
    try:
        datetime.datetime.strptime(v, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def row_refusal(row: Any) -> Optional[str]:
    """Why ROW is no row of the ref, naming the field and never its value, or None."""
    if not isinstance(row, dict) or type(row.get("v")) is not int or row["v"] != VERSION:
        return "not a version %d row" % VERSION
    state, outcome = row.get("state"), row.get("outcome")
    if state == "idle":
        keys = frozenset(("v", "state", "last"))
    elif state == "ask":
        keys = ASK_KEYS
    elif state == "taken":
        keys = ASK_KEYS | {"nonce"}
    elif state == "answer":
        if outcome not in OUTCOMES:
            return "no such outcome"
        keys = ASK_KEYS | {"nonce", "outcome"} | ({"provider"} if outcome != "no-start" else set()) \
            | ({"evidence"} if outcome in EVIDENCE else set())
    else:
        return "no such state"
    if row.keys() != keys:
        return "not the keys of this %s row" % state
    if state == "idle":
        return None if row["last"] is None or _hex(row["last"], HEX32) else "last is no id"
    for key, (low, high) in BOUNDS.items():
        if type(row[key]) is not int or not low <= row[key] <= high:   # a bool is an int to isinstance
            return "%s is out of bounds" % key
    if not _hex(row["id"], HEX32) or not _hex(row.get("nonce", row["id"]), HEX32):
        return "the id or the nonce is not 32 hex"
    if not _updated_ok(row["updated"]):
        return "updated is no GitHub time"
    if "provider" in keys and row["provider"] not in PROVIDERS:
        return "no such provider"
    if "evidence" in keys and not _hex(row["evidence"], EVIDENCE[outcome]):
        return "not the evidence of this outcome"
    return None


def encode(row: Any) -> bytes:
    """ROW as the ref holds it. JudgeError `invalid` for no such row, so none is ever written."""
    why = row_refusal(row)
    if why:
        raise JudgeError("invalid", why)
    return (json.dumps(row, sort_keys=True) + "\n").encode("ascii")


def decode(blob: bytes) -> Row:
    """The row in BLOB, or JudgeError `torn`. Only encode's own bytes pass: a key given twice, a 1.0 or a trailing word
    parses to a good row and is refused by the compare."""
    try:
        row = json.loads(blob.decode("ascii"))
    except (ValueError, RecursionError):
        raise JudgeError("torn", "%s does not parse" % FILE) from None
    why = row_refusal(row)
    if why or encode(row) != blob:
        raise JudgeError("torn", "%s: %s" % (FILE, why or "not as this store writes it"))
    return dict(row)


def new_ask(issue: int, github_id: int, updated: str, at: int) -> Row:
    """An ask under a fresh random id, which the desk saves before it offers it."""
    row = {"v": VERSION, "state": "ask", "id": secrets.token_hex(16), "issue": issue, "github_id": github_id,
           "updated": updated, "at": at}
    encode(row)
    return row


def _asked(row: Row) -> Row:
    """The ask ROW was made from; an idle row has none."""
    return dict({k: v for k, v in row.items() if k in ASK_KEYS}, state="ask") if row["state"] != "idle" else {}


def _based(base: Any) -> None:
    if not _hex(base, HEX40):
        raise JudgeError("invalid", "base is no commit")


def _want(row: Any, state: str) -> None:
    encode(row)
    if row["state"] != state:
        raise JudgeError("invalid", "the caller's row is no %s" % state)


Step = Union[Result, Row]   # a judge's word on the row it read: stop with this, or write this


class _Judge:
    """The store's methods, over dispatch-queue's Fleet (open_store): its clone, lock, fetch and leased push."""
    name = "judge"
    q: Any
    url: str
    ref: str
    git: Callable[..., Any]
    gitb: Callable[..., Any]
    faults: tuple[type[Exception], ...]   # what the clone, git and the filesystem raise
    fetch: Callable[..., str]
    push: Callable[..., tuple[str, str]]
    clock: Callable[[], float]

    def _queue_only(self, *a: Any, **k: Any) -> NoReturn:
        raise NotImplementedError("refs/regatta/judge is read and written by judge_store alone, never from a cache")

    do = write = view = entries = read = register_copy = cached = cached_view = _queue_only

    def down_key(self) -> tuple[str, str]:
        return (self.url, self.ref)   # its own mark: a judge read that timed out never sends a queue write to the outbox

    def look(self) -> tuple[str, Row]:
        """(sha, row) of the ref, freshly fetched."""
        sha = self.fetch()
        if not sha:   # fetch says "" too where its rev-parse gave no answer
            if self.git("rev-parse", "-q", "--verify", self.ref).returncode != 1:
                raise JudgeError("unread", "the fetched ref did not read")
            raise JudgeError("torn", "%s is not there" % REF)
        r = self.gitb("ls-tree", "-z", "-l", sha, timeout=30)
        if r.returncode != 0:
            raise JudgeError("unread", "the ref's tree did not list")
        meta, _, name = r.stdout.partition(b"\t")
        bits = meta.split()
        if name != FILE.encode() + b"\0" or len(bits) != 4 or bits[:2] != [b"100644", b"blob"]:
            raise JudgeError("torn", "the ref does not hold %s alone, a regular file" % FILE)
        if not bits[3].isdigit() or int(bits[3]) > ROW_MAX:
            raise JudgeError("torn", "%s is over %d bytes" % (FILE, ROW_MAX))
        r = self.gitb("cat-file", "blob", bits[2].decode("ascii"), timeout=30)
        if r.returncode != 0:
            raise JudgeError("unread", "%s did not read" % FILE)
        return sha, decode(r.stdout)

    def commit(self, row: Row) -> str:
        """An orphan commit of ROW alone. Its message holds a word of its own, so no two writes share a sha and a lease
        never matches an earlier row that reads the same."""
        blob = self.q._sha(self.git("hash-object", "-w", "--no-filters", "--stdin", input=encode(row).decode("ascii")), FILE)
        tree = self.q._sha(self.git("mktree", input="100644 blob %s\t%s\n" % (blob, FILE)), "the judge tree")
        return str(self.q._sha(self.git("commit-tree", tree, "-m", "judge\n\nwrite %s" % uuid.uuid4().hex), "the judge commit"))

    def age(self, row: Row) -> float:
        """How long ago ROW's ask was issued, by this store's clock."""
        age = self.clock() - row["at"]
        if age < -SKEW_S:
            raise JudgeError("clock", "the ask was issued %d s ahead of this clock" % -age)
        return age

    def move(self, judge: Callable[[str, Row], Step]) -> Result:
        """Write what JUDGE makes of the row. It is asked again at every fresh fetch. A lost push is tried again only
        while JUDGE still wants the write, and a push that went through though it read as lost is known by its sha."""
        sent: set[str] = set()
        try:
            return self._tries(judge, sent)
        except (JudgeError, *self.faults) as e:
            if not sent or getattr(e, "kind", "unread") != "unread":
                raise
            raise JudgeError("unsure", "no word on a push that was sent (%s)" % e) from e

    def _tries(self, judge: Callable[[str, Row], Step], sent: set[str]) -> Result:
        text, base, leased = "", "", False
        for left in range(TRIES, -1, -1):
            sha, row = self.look()
            if sha in sent:
                return Result("ok", sha, row)
            if sha == base:
                sent.clear()   # what was lost over this row did not land: no push is in doubt
            base = sha
            step = judge(sha, row)
            if isinstance(step, Result):
                return step
            if not left:
                break
            commit = self.commit(step)
            sent.add(commit)
            word, text = self.push(commit, sha)
            if word == "ok":
                return Result("ok", commit, step)
            if word != "lost":
                raise JudgeError("refused" if word == "refused" else "unsure", "the push: %s" % text)
            leased = leased or bool(self.q.PUSH_LOST.search(text.lower()))
            time.sleep(random.uniform(0.1, 0.4) * (TRIES + 1 - left))
        said = ([x for x in text.splitlines() if "rejected]" in x] or [text])[0].strip()
        if not leased:   # push_verdict calls a rejection it does not know lost
            raise JudgeError("refused", "the push, %d times: %s" % (TRIES, said))
        raise JudgeError("contended", "%d pushes were lost while the row stood: %s" % (TRIES, said))


def open_store(q: Any, clock: Optional[Callable[[], float]] = None) -> Any:
    """The store on this host's queue home. Q is the dispatch-queue module, CLOCK its own `now` unless given."""
    lines, why = q.common.config_read("wharf-runs/queue-repo")
    url = None if why else q.home_of(lines)
    if not url:
        raise JudgeError("config", "wharf-runs/queue-repo %s" % ("does not read" if why else "names no home here"))

    class JudgeStore(_Judge, q.Fleet):   # type: ignore[misc]   # Q is loaded by path, so its Fleet has no static type
        faults = (q.Unreachable, q.Torn, OSError, ValueError, subprocess.SubprocessError)

        def __init__(self) -> None:
            q.Fleet.__init__(self, url, REF)
            self.q, self.clock = q, clock or q.now

    return JudgeStore()


def _run(store: Any, do: Callable[[], Result]) -> Result:
    """DO's Result. What the queue's clone, git or the filesystem raises is a JudgeError too: no failure of any verb
    reaches a pass as another exit."""
    try:
        return do()
    except store.faults as e:
        raise JudgeError("unread", str(e) or type(e).__name__) from e


def get(store: Any) -> Result:
    """The row as it stands, freshly fetched."""
    return _run(store, lambda: Result("ok", *store.look()))


def offer(store: Any, base: str, ask: Row) -> Result:
    """The desk publishes ASK over BASE, the idle commit it saved with it. `lost` once the ref moved from BASE: an
    earlier try of this very offer may be what stands, so read the row."""
    _want(ask, "ask")
    _based(base)

    def judge(sha: str, row: Row) -> Step:
        if sha != base:
            return Result("lost", sha, row)
        if row["state"] != "idle" or row["last"] == ask["id"]:
            raise JudgeError("invalid", "an offer goes over an idle row, under an id it has not retired")
        return Result("expired", sha, row) if store.age(ask) >= START_S else ask

    return _run(store, lambda: store.move(judge))


def take(store: Any, ask: Row) -> Result:
    """A reader takes ASK, the row it prepared from, under a nonce of this call alone. On `ok` the row is what `answer`
    asks for. The row of a `lost` take comes without its nonce, so `answer` refuses it."""
    _want(ask, "ask")
    mine = dict(ask, state="taken", nonce=secrets.token_hex(16))

    def judge(sha: str, row: Row) -> Step:
        if row == mine:
            return Result("ok", sha, row)   # this call's own push, though it read as lost: the nonce says so
        if row != ask:
            if row.get("id") == ask["id"] and _asked(row) != ask:
                raise JudgeError("invalid", "the ask changed under its id")
            return Result("lost", sha, {k: v for k, v in row.items() if k != "nonce"})
        return Result("expired", sha, row) if store.age(row) >= START_S else mine

    return _run(store, lambda: store.move(judge))


def answer(store: Any, taken: Row, outcome: str, provider: Optional[str] = None, evidence: Optional[str] = None) -> Result:
    """The reader that holds TAKEN answers it. `expired` past the time to post, or once the desk retired the id. Any other
    row that is not TAKEN is an error: an answer nobody waits for is never put."""
    _want(taken, "taken")
    said = {"outcome": outcome, "provider": provider, "evidence": evidence}
    new = dict(taken, state="answer", **{k: v for k, v in said.items() if v is not None})
    encode(new)

    def judge(sha: str, row: Row) -> Step:
        if row == new:
            return Result("ok", sha, row)   # this call's own, posted before: the nonce says so
        if row["state"] == "idle" and row["last"] == taken["id"]:
            return Result("expired", sha, row)
        if row.get("id") != taken["id"] and store.age(taken) >= POST_S:
            return Result("expired", sha, row)   # the desk went on to its next question
        if row != taken:
            raise JudgeError("invalid", "the ref does not hold this take")
        return Result("expired", sha, row) if store.age(row) >= POST_S else new

    return _run(store, lambda: store.move(judge))


def retire(store: Any, base: str, ask_id: str) -> Result:
    """The desk puts the ref back to idle, naming ASK_ID, over BASE, the commit it last read. Over an idle row this
    fences an offer still on its way. `ok` too where the ref names ASK_ID retired already. `lost` once the ref moved from BASE, `waiting` while a take may still answer."""
    new = {"v": VERSION, "state": "idle", "last": ask_id}
    encode(new)
    if ask_id is None:
        raise JudgeError("invalid", "retire names an id")
    _based(base)

    def judge(sha: str, row: Row) -> Step:
        if row == new:
            return Result("ok", sha, row)
        if sha != base:
            return Result("lost", sha, row)
        if row["state"] != "idle" and row["id"] != ask_id:
            raise JudgeError("invalid", "the ref holds another id")
        if row["state"] == "taken" and store.age(row) < ACCEPT_S:
            return Result("waiting", sha, row)
        return new

    return _run(store, lambda: store.move(judge))
