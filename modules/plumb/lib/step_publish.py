"""step_publish — the fortnight's verdict written, and a miss told to the scope's skipper (queue-root-cause S24, R15, G2).

`write(verdict, ask, run, folder, now, say)` publishes what step_verdict judged as the scope's `wharf-runs/tug-s1`, through
dispatch-queue's `tug publish` alone: `pass` or `fail` as it stands, nothing for `unread`. A fail owes a miss report, counts
and dates alone: one `hail` to the session that holds the scope's ships on this host, and once a road took it the
window is marked sent. Until then the scope's receipt keeps it owed, which holds the scope dry and refuses a pass, and the
same line again delivers it: the counts are kept in FOLDER from before the publication, with whether they were hailed, so
a report is sent as it was judged and once. A hail cut short may have been posted: it reads as not delivered and may be heard twice.

`barred(common, env)` and `amiss(ask, now)` are asked before anything is read. RUN(tool, args, seconds, env) runs a peer's tool:
(its exit, None for no answer; stdout; stderr). Exits: 0 published, and any miss report delivered; 2 no verdict changed;
3 published and not verified; 4 unread or not told; 5 the miss report is still owed, the verdict standing.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import json
import os
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any, NamedTuple, Optional

import step_capture
from step_capture import DAY

FORTNIGHT = 14 * DAY
FRESH = 7 * DAY   # how long after its close a window may still be judged: the next capture is at most four days off
REFUSED, UNVERIFIED, UNTOLD, OWED = 2, 3, 4, 5
READ_S, HAIL_S = 600, 120
PUBLISH_S = 3600   # its own fleet calls may take 45 minutes, and one that is killed leaves the key locked
# jobs' environments with no unattended marker: the first two as dispatch-queue's job_caller has them, the last as plumb's asks does
JOBS = ("SKIPPER_SCOPE", "WEEKLY_RUN", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS")
EARLY = ("built", "land")   # gates most stops of which move on within seconds, so they pull towards a miss (S23's note)
COUNTS = ("numerator", "denominator", "early", "early_qualified")
TAKEN = ("delivered", "queued", "held")   # hail's exit 0: posted, though not yet read
STANDS = {0: "published", REFUSED: "no verdict was changed: what stood before stands (`dispatch-queue tug receipt` says what)",
          UNVERIFIED: "published and not verified, so the scope is dry: run the same line again once what it names is settled",
          UNTOLD: "the publication could not be told: ask `dispatch-queue tug receipt`"}
Run = Callable[[str, list[str], int, Optional[dict[str, str]]], tuple[Optional[int], str, str]]
Say = Callable[[str], None]


class Ask(NamedTuple):
    scope: str
    rollout: int
    since: int
    until: int
    over: bool = False
    dry: bool = False


class Stop(Exception):
    """Nothing more may be written; its exit and why."""

    def __init__(self, code: int, why: str) -> None:
        super().__init__(why)
        self.code = code


def barred(common: Any, env: Mapping[str, str]) -> Optional[str]:
    """The variable that makes this caller no person's own, or None."""
    label = common.unattended_caller(env)
    if label:
        return str(label).partition("=")[0]
    depth = env.get("DISPATCH_DEPTH") or "0"
    if (int(depth) if depth.isdecimal() else 0) > bool(env.get("DISPATCH_LABEL")):   # a run's own is one
        return "DISPATCH_DEPTH"
    if env.get("CLAUDE_CODE_SESSION_ATTENDED") == "0":   # a `claude -p` no launcher of ours started
        return "CLAUDE_CODE_SESSION_ATTENDED=0"
    return next((k for k in JOBS if env.get(k)), "DISPATCH_WIP_UNATTENDED" if env.get("DISPATCH_WIP_UNATTENDED") == "1" else None)


def amiss(ask: Ask, now: int) -> Optional[str]:
    """Why ASK names no window a verdict may be published for, or None."""
    if ask.scope in ("", "*"):
        return "a verdict is one scope's: --scope NAME"
    if ask.until - ask.since != FORTNIGHT:
        return "the window is a fortnight: --since T alone, or --until 14 days after it"
    if not 0 < ask.rollout <= ask.since:
        return "--rollout T, the instant the captures were armed, at or before --since"
    return "the window has not closed yet" if ask.until > now else None


def _last(text: str) -> str:
    return (text.strip().splitlines() or ["no answer"])[-1]


def receipt(run: Run, scope: str) -> tuple[str, Optional[dict[str, Any]]]:
    """(the scope's word, its receipt of this verdict or None), as the queue's ref holds it now."""
    code, text, err = run("dispatch-queue", ["tug", "receipt", "--project", scope, "--json"], READ_S, None)
    try:
        doc = json.loads(text) if code in (0, 3) else None   # 3: it holds the scope dry, and says so in the same words
        word, row = doc["word"], doc["receipts"].get("s1")
        if row is not None:
            row = {k: row[k] for k in ("state", "result", "rollout", "until", "owed", "sent_until")}
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise Stop(UNTOLD, "the scope's receipt does not read: %s" % _last(err)) from None
    return str(word), row


def _kept(path: Path) -> Optional[dict[str, Any]]:
    """The counts of that window's fail as it was put out from here, None where none was: one that was never published leaves none."""
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
        return {**{k: int(got[k]) for k in (*COUNTS, "rollout")}, "hailed": got["hailed"] is True}
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        raise Stop(REFUSED, "the counts kept of that window do not read, so whether its miss was told is not known") from None


def _keep(path: Path, counts: dict[str, Any]) -> None:
    draft = path.with_name(".%s.%d" % (path.name, os.getpid()))
    draft.unlink(missing_ok=True)
    step_capture.write(draft, json.dumps(counts, sort_keys=True))
    os.replace(draft, path)


@contextlib.contextmanager
def _alone(folder: Path) -> Iterator[None]:
    """The one run here that writes, from before the receipt and the kept counts are read: two would both tell a miss."""
    try:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        f = open(folder / "tug-s1.lock", "w", encoding="utf-8")   # never removed: its inode is the lock
    except OSError as x:
        raise Stop(REFUSED, "nothing changed: the verdicts' folder here cannot be written (%s)" % type(x).__name__) from None
    with f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Stop(REFUSED, "nothing changed: another run here is publishing a verdict") from None
        yield


def _never(run: Run, ask: Ask, code: int) -> bool:
    """Whether a fail that ended in CODE is on no host, so its counts are not those of another host's: a refusal, or an exit
    that could not tell, where the receipt reads and owes no such window."""
    if code != UNTOLD:
        return code == REFUSED
    try:
        row = receipt(run, ask.scope)[1]
    except Stop:
        return False
    return row is None or ask.until not in row["owed"]


def _publish(run: Run, ask: Ask, result: str, counts: dict[str, Any], report: str, say: Say) -> int:
    code, text, err = run("dispatch-queue", [
        "tug", "publish", "tug-s1", "--project", ask.scope, "--result", result, "--rollout", str(ask.rollout), "--since", str(ask.since),
        "--until", str(ask.until), "--why", "fortnight: %d of %d judged stops qualified" % (counts["numerator"], counts["denominator"]),
        *(["--report", report] if report else []), *(["--over"] if ask.over else []), *(["--dry-run"] if ask.dry else [])], PUBLISH_S, None)
    for x in (text.strip(), err.strip()):
        if x:
            say(x)
    return code if code in STANDS else UNTOLD


def holders(status: Any, scope: str) -> list[tuple[str, Optional[str]]]:
    """(session, its Talk page or None) of each live skipper that holds SCOPE's ships, from `helm skipper --status --json`: the one
    the scope's record names alone, where it is among them."""
    try:
        row = next(s for s in status["scopes"] if s["scope"] == scope)
        record = row.get("record") or {}
        live = {x["session"] for h in row["holders"] if h["holder"] == "skipper · %s" % scope
                for x in h["ships"] if x["session"] and x["session_alive"] is True and not x["lapsed"]}
        mine = record.get("session") in live
    except (StopIteration, KeyError, TypeError, AttributeError):
        return []
    return [(str(record["session"]), record.get("space") or None)] if mine else [(str(x), None) for x in live]


def miss(ask: Ask, counts: dict[str, Any], stands: bool) -> str:
    """The report: counts and dates, no name (hail takes 400 characters); STANDS, whether the scope still reads fail."""
    since, until, rollout = (dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ") for t in (ask.since, ask.until, ask.rollout))
    return ("this scope's tug fortnight is a miss: %d of %d judged stops waited over an hour or were a person's to move, and a pass takes "
            "more than half. Built or landing stops: %d of the judged, %d of them such. Window %s to %s, rollout %s. It was published as a fail%s. "
            "Nothing is asked." % (*(counts[k] for k in COUNTS), since, until, rollout, ", which keeps the tug dry here" if stands else ""))


def _hail(run: Run, ask: Ask, counts: dict[str, Any], stands: bool) -> tuple[bool, str]:
    """Whether a road took the miss report, or with ASK.dry whether one would be tried, and the words for it."""
    code, text, err = run("helm", ["skipper", "--status", "--json"], READ_S, None)
    try:
        status = json.loads(text) if code == 0 else None
    except (ValueError, RecursionError):
        status = None
    to = holders(status, ask.scope)
    if len(to) != 1:
        return False, ("helm skipper --status does not read: %s" % _last(err) if status is None else "two live sessions hold this scope's ships "
                       "here and its record names neither" if to else "no live skipper holds this scope's ships on this host")
    if ask.dry:
        return True, "would hail the scope's skipper: %s" % miss(ask, counts, stands)
    session, space = to[0]
    env = {k: v for k, v in os.environ.items() if k != "HAIL_SPACE"}   # the skipper's page, never one this process was handed
    env.update({"HAIL_FROM": "step-report"}, **({"HAIL_SPACE": space} if space else {}))
    # `now`: a skipper at work refuses it, and the same line again is the retry; a subscription could lapse unsaid
    code, text, err = run("hail", [session, "--kind", "report", "--when", "now", "--no-file", "--json", "--text", miss(ask, counts, stands)], HAIL_S, env)
    try:
        got = json.loads(text)
        verdict, why = str(got["verdict"]), str(got.get("why") or "")
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        verdict, why = "no answer", _last(err)
    return code == 0 and verdict in TAKEN, "miss report: %s%s" % (verdict, " (%s)" % why if why else "")


def _deliver(run: Run, ask: Ask, counts: dict[str, Any], stands: bool, path: Path, say: Say) -> int:
    lost = ""
    if not counts["hailed"]:
        taken, words = _hail(run, ask, counts, stands)
        if taken and not ask.dry:   # before a word is said: a caller that has gone may end this run there
            try:
                _keep(path, {**counts, "hailed": True})
            except OSError as x:
                lost = type(x).__name__
        say(words)
        if lost:
            say("that it was delivered could not be kept (%s): should the mark below fail, the next run hails again" % lost)
        if not taken:
            say("the miss report is still owed, and the scope is dry until it is delivered: run the same line again, here, once a live skipper of the scope is idle")
            return OWED
    code = _publish(run, ask, "fail", counts, "sent", say)
    if code and not ask.dry:
        say("the miss report was delivered and is not marked so: run the same line again, here%s" % ("" if lost else "; it sends no second one"))
        return OWED
    return code


def write(verdict: Mapping[str, Any], ask: Ask, run: Run, folder: Path, now: int, say: Say) -> int:
    with contextlib.nullcontext() if ask.dry else _alone(folder):
        return _write(verdict, ask, run, folder, now, say)


def _write(verdict: Mapping[str, Any], ask: Ask, run: Run, folder: Path, now: int, say: Say) -> int:
    word, row = receipt(run, ask.scope)
    path = folder / ("tug-s1-%s-%d.json" % (word, ask.until))
    kept, early = _kept(path), [verdict["gates"][k] for k in EARLY if k in verdict["gates"]]
    counts = dict(zip(COUNTS, (verdict["numerator"], verdict["denominator"], sum(g["judged"] for g in early), sum(g["qualified"] for g in early))))
    result, owed = verdict["result"], row is not None and ask.until in row["owed"]
    writing = row is not None and row["until"] == ask.until and row["state"] == "writing" and row["result"] != "off"   # begun in
    # time, and to be settled: an `off` is a person's, and its own line settles it
    gone = "; a fail of it was put out from here and no receipt says so now: if it was published, publish it again by hand (`dispatch-queue tug " \
           "publish tug-s1 --result fail --report owed`), then the same line tells it" if row is None and kept else ""
    if row is not None and row["result"] == "off" and row["until"] == ask.until and not owed:
        raise Stop(REFUSED, "nothing changed: a person set that window off. To undo that, publish it by hand (`dispatch-queue tug publish tug-s1`)")
    was = None if row is None or not owed else row["rollout"] if row["until"] == ask.until else kept and kept["rollout"]
    if was and was != ask.rollout:
        raise Stop(REFUSED, "nothing changed: that window's miss was published with --rollout %d, and its report is still owed: give that one" % was)
    if owed and kept:   # what was published stands, whatever the logs say by now
        result, counts = "fail", kept
    elif not (owed or writing) and now - ask.until > FRESH:
        raise Stop(REFUSED, "the window closed over %d days ago: judge a newer one%s" % (FRESH // DAY, gone))
    if result not in ("pass", "fail"):
        raise Stop(UNTOLD, "nothing published: the window is unread (%s)%s" % (" ".join(verdict["why"]), "; its miss report is owed, and the counts "
                   "are kept on the host that published them" if owed else gone))
    counts = {**counts, "rollout": ask.rollout, "hailed": bool(kept and kept["hailed"])}
    if not owed or writing or result == "pass":
        if result == "fail" and not ask.dry:   # before the publication: one cut short still has its counts
            try:
                _keep(path, counts)
            except OSError as x:
                raise Stop(REFUSED, "nothing published: the miss's counts cannot be kept here (%s)" % type(x).__name__) from None
        code = _publish(run, ask, result, counts, "owed" if result == "fail" else "", say)
        if result == "fail" and not ask.dry and _never(run, ask, code):
            with contextlib.suppress(OSError):
                if kept:
                    _keep(path, kept)
                else:
                    path.unlink()
        say("%s: %s" % (result, "a dry run, nothing written" if ask.dry else STANDS[code]))
        if code or result == "pass":
            return code
        if ask.dry:   # nothing is owed yet that a mark could find
            told = counts["hailed"] or (row is not None and not owed and row["sent_until"] >= ask.until)
            if told:
                return 0
            tried, words = _hail(run, ask, counts, True)
            say(words)
            return 0 if tried else OWED
        try:
            row = receipt(run, ask.scope)[1]
        except Stop as x:
            say(str(x))
            row = None
        if row is None:
            say("whether its miss report is owed is not known: run the same line again, here")
            return OWED
        if ask.until not in row["owed"]:
            say("its miss report was delivered before")
            return 0
    return _deliver(run, ask, counts, row is not None and row["result"] == "fail", path, say)
