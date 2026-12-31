#!/usr/bin/env python3
"""tugpublish.py — the receipts of the tug's published verdicts (S29 of docs/queue-root-cause-2026-12-15.md).

Pure stdlib, Python 3.9: no git, no process. dispatch-queue's `tug publish` runs the protocol over these rules and
`tug receipt` reads them; the switches themselves are queue_blame.py's (tug_view).

A verdict is a line on every host (`wharf-runs/tug-s1`, `wharf-runs/tug-s2`), written host by host, so a line alone does
not say that the fleet took it, nor which window earned it. The receipt does: tug.json, a root file of the scope's
queue ref, which every write of that ref carries.

    {"scopes":  {<word>: {"s1": ROW, "s2": ROW,       in the scope's own store
                          "armed": {"rollout", "trial"}}},   the rollout an attended write armed (S47's), its trial id where
                                                             the scope has no verdicts
     "passes":  {<word>: {"host", "at", "until", "gen", "live"}},   in the scope's own store: the host whose tug pass runs (S2),
                                                             which pass it is, and whether that pass may act (S44; none may before S57)
     "landings": {<word>: …},                         in the scope's own store: tugland.py's receipts of its moves (S44)
     "writing": {<key>: {"id", "host", "until"}}}     in the fleet's store: one publication of a key at a time

One file on each host holds every scope's line of a key, and `regatta limit` reads and writes a peer's in two unlocked
calls: two scopes' writers could lose one line there, so a key is locked across scopes, not per scope.

ROW: state (`writing` until the fleet's read-back agreed, then `verified`), id (the publication's), rollout, since and
until (UTC epochs), result, owed (the ends of the windows whose miss report is undelivered, an earlier window's kept by a
later verdict), sent_until (the last window end whose report was delivered, else 0), at, host. A row is invalidated
before any host is written and keeps its window, so an interrupted publication reads dry and still refuses an older one."""
from __future__ import annotations

import json
import re
from typing import Any

FILE = "tug.json"
FIELDS = {"wharf-runs/tug-s1": "s1", "wharf-runs/tug-s2": "s2"}   # each writer's one field; tug-live is no verdict
RESULTS = ("pass", "fail", "off")
CHILD_S = 15 * 60   # each `regatta limit` call's bound: killed past it
PASS_MOST = 3600    # the longest period a pass may have
PASS_SKEW = 300     # how far ahead another host's clock may stand and its pass lease still hold
LEASE_S = 45 * 60   # a key's lock, longer than both calls together, so a taken-over writer has stopped writing


# the way on where an older writer dropped a receipt: a newer window's fail refuses an older one's
OWED_AGAIN = "publish again every fail whose miss report is still owed (--report owed), the oldest window first"


class Held(Exception):
    """This publication may not go on; its text says why."""


def parse(body: bytes) -> dict[str, Any]:
    """tug.json's document, {} for no file. ValueError for one that does not read: never an empty one, which would
    drop another scope's receipt at the next write."""
    if not body:
        return {}
    try:
        doc = json.loads(body.decode("utf-8"))
    except RecursionError:
        raise ValueError("nested too deep")
    if not isinstance(doc, dict) or not all(isinstance(doc.get(k, {}), dict) for k in ("scopes", "writing")):
        raise ValueError("no receipts document")
    for row in list(doc.get("scopes", {}).values()) + list(doc.get("writing", {}).values()):
        if not isinstance(row, dict):
            raise ValueError("a row is no object")
    for scope in doc.get("scopes", {}).values():
        if not all(row_ok(r) for f, r in scope.items() if f in ("s1", "s2")):
            raise ValueError("a receipt does not read")
    if not all(_epoch(r.get("until")) for r in doc.get("writing", {}).values()):
        raise ValueError("a lock does not read")
    return doc


def row_ok(row: Any) -> bool:
    return (isinstance(row, dict) and all(_epoch(row.get(k)) for k in ("rollout", "since", "until"))
            and row.get("result") in RESULTS and isinstance(row.get("owed"), list) and all(map(_epoch, row["owed"]))
            and (row.get("sent_until") == 0 or _epoch(row.get("sent_until")))
            and row.get("state") in ("writing", "verified") and isinstance(row.get("id"), str))


def _epoch(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v > 0


def window_error(rollout: int, since: int, until: int, now: int) -> str | None:
    """Why this window earns no verdict, or None. A window opens inside its rollout and has closed."""
    if not 0 < rollout <= since < until:
        return "a window runs from --since to a later --until, and starts no earlier than its --rollout"
    return "the window has not closed yet" if until > now else None


def refusal(old: dict[str, Any] | None, row: dict[str, Any]) -> str | None:
    """Why ROW may not follow OLD, this writer's receipt for the scope, or None."""
    if old is None:
        return None
    if old["owed"] and row["result"] == "pass":
        return "a miss report is not delivered yet (window ending %s)" % ", ".join(map(str, old["owed"]))
    if row["rollout"] < old["rollout"]:
        return "a newer rollout has a receipt"
    if row["until"] < old["until"]:
        return "a newer window has a receipt"
    if row["until"] == old["until"] and row["result"] == "pass" and old["result"] != "pass":
        return "this window's result was %s: a pass takes a newer one" % old["result"]
    return None


def lock(doc: dict[str, Any], key: str, pid: str, host: str, now: int) -> dict[str, Any]:
    """DOC with KEY held by publication PID; Held where another's lock stands."""
    cur = doc.get("writing", {}).get(key)
    if cur and cur["until"] > now and cur.get("id") != pid:
        raise Held("%s is being published from %s; its lock ends in %d min at most" % (
            key, cur.get("host") or "another host", (cur["until"] - now) // 60 + 1))
    return dict(doc, writing=dict(doc.get("writing", {}), **{key: {"id": pid, "host": host, "until": now + LEASE_S}}))


def unlock(doc: dict[str, Any], key: str, pid: str) -> dict[str, Any]:
    """DOC without PID's lock of KEY; another's stays."""
    keep = {k: v for k, v in doc.get("writing", {}).items() if k != key or v.get("id") != pid}
    return dict(doc, writing=keep)


def holds(doc: dict[str, Any], key: str, pid: str, now: int) -> bool:
    cur = doc.get("writing", {}).get(key) or {}
    return cur.get("id") == pid and cur["until"] > now


def pass_holder(doc: dict[str, Any], word: str, host: str, now: int, period: int) -> dict[str, Any] | None:
    """The lease row of another host that holds scope WORD's tug pass at NOW, or None: none held, HOST's own, one run out,
    or one that does not read or ends past what any holder may take (a clock ahead). This lease guards who runs a pass
    and no verdict, so a torn row is taken over and never makes the document unreadable."""
    rows = doc.get("passes")
    row = rows.get(word) if isinstance(rows, dict) else None
    if not isinstance(row, dict) or not isinstance(row.get("host"), str) or not row["host"] or not _epoch(row.get("until")):
        return None
    return row if row["host"].lower() != host.lower() and now < row["until"] <= now + 2 * period + PASS_SKEW else None


def take_pass(doc: dict[str, Any], word: str, host: str, now: int, period: int, gen: str = "", live: bool = False) -> dict[str, Any]:
    """DOC with scope WORD's pass leased to HOST for two PERIODs, so a holder silent that long loses it; Held where
    another host's lease stands. GEN names this one pass: the next, the same host's too, ends what it may write. LIVE, a
    pass that may act; a dry one takes the word off."""
    cur = pass_holder(doc, word, host, now, period)
    if cur:
        raise Held("%s runs this scope's pass" % cur["host"])
    rows = doc.get("passes") if isinstance(doc.get("passes"), dict) else {}
    return dict(doc, passes=dict(rows, **{word: dict({"host": host, "at": now, "until": now + 2 * period},
                                                    **({"gen": gen} if gen else {}), **({"live": True} if live else {}))}))


def pass_why(doc: dict[str, Any], word: str, host: str, gen: str, now: int) -> str | None:
    """Why HOST's pass GEN may not act for scope WORD at NOW, or None."""
    rows = doc.get("passes")
    row = rows.get(word) if isinstance(rows, dict) else None
    if not isinstance(row, dict) or not _epoch(row.get("until")) or not now < row["until"] <= now + 2 * PASS_MOST + PASS_SKEW:
        return "no tug pass of this scope is running"
    if not gen or row.get("gen") != gen or str(row.get("host")).lower() != host.lower():
        return "another pass of this scope has its lease"
    return None if row.get("live") is True else "this scope's pass is a dry one"


def unarmed_why(doc: dict[str, Any], word: str) -> str | None:
    """Why no rollout is armed that scope WORD's receipts were earned in, or None. Two receipts can agree with each other
    from before the tug was turned off and on again. A scope with none needs its attended trial's own id."""
    rows = doc.get("scopes", {}).get(word) or {}
    armed = rows.get("armed")
    if not isinstance(armed, dict) or not _epoch(armed.get("rollout")):
        return "no rollout is armed"
    got = [rows[f]["rollout"] for f in ("s1", "s2") if f in rows]
    if not got:
        return None if isinstance(armed.get("trial"), str) and armed["trial"] else "no trial is armed, and the scope has no verdict"
    if len(got) == 1:
        return "only one of its two verdicts has a receipt"
    return None if set(got) == {armed["rollout"]} else "its receipts are of another rollout than the armed one"


def put(doc: dict[str, Any], word: str, field: str, row: dict[str, Any]) -> dict[str, Any]:
    """DOC with this writer's FIELD of scope WORD alone replaced."""
    scopes = doc.get("scopes", {})
    return dict(doc, scopes=dict(scopes, **{word: dict(scopes.get(word, {}), **{field: row})}))


def invalidate(doc: dict[str, Any], word: str, field: str, row: dict[str, Any], report: str, failing: list[str],
               offs: list[str]) -> dict[str, Any]:
    """DOC with ROW in place as `writing`, before any host is written; Held where refusal() says no. A miss report
    stays owed until its own window's is said to be sent, here too, since a delivery waits for no read-back; one said so
    is never owed again. FAILING and OFFS, the live hosts whose switch reads fail, and off by the scope's own line: with no
    receipt, that verdict lost its own to an older writer, its window and owed reports with it, and an off may stand over
    a fail. Only the publisher can say then that no report was owed: REPORT `none`, which counts nowhere else. REPORT
    `sent` marks a report and never turns its own window's standing verdict: it goes on only as that window's fail."""
    old = doc.get("scopes", {}).get(word, {}).get(field)
    why = refusal(old, row)
    if report == "sent" and old and old["until"] == row["until"] and old["result"] != "fail":
        why = ("no miss report of that window is owed, and its verdict is %s now: the line without --report sent publishes "
               "the fail" % old["result"])
    if old is None and failing and row["result"] != "fail":
        why = "%s reads fail and its receipt is gone: publish that fail again first; %s" % (", ".join(failing), OWED_AGAIN)
    elif old is None and offs and (row["result"] == "pass" or row["result"] == "off" and report != "none" or report == "sent"):
        why = "%s reads off by the scope's own line and its receipt is gone: %s, else that off with --report none" % (
            ", ".join(offs), OWED_AGAIN)
    if why:
        raise Held(why)
    owed, sent = set(old["owed"]) if old else set(), old["sent_until"] if old else 0
    if report == "owed" and sent != row["until"]:
        owed.add(row["until"])
    new = dict(row, state="writing", owed=sorted(owed), sent_until=sent)
    return put(doc, word, field, _settled(new, row["until"]) if report == "sent" else new)


def restore(doc: dict[str, Any], word: str, field: str, pid: str, old: dict[str, Any] | None) -> dict[str, Any]:
    """DOC with OLD back in the place of publication PID's row, for a pass that wrote no host; Held where PID's is gone.
    A pass alone: a refused fail or off leaves the scope dry, and OLD then owes no report a delivery could have settled."""
    if (doc.get("scopes", {}).get(word, {}).get(field) or {}).get("id") != pid:
        raise Held("its receipt changed while it ran")
    if old is not None:
        return put(doc, word, field, old)
    rows = {f: r for f, r in doc["scopes"][word].items() if f != field}
    scopes = {w: r for w, r in doc["scopes"].items() if w != word}
    return dict(doc, scopes=dict(scopes, **({word: rows} if rows else {})))


def _settled(row: dict[str, Any], end: int) -> dict[str, Any]:
    return dict(row, owed=[x for x in row["owed"] if x != end], sent_until=max(row["sent_until"], end))


def _unverified_fail(row: dict[str, Any], until: int) -> bool:
    return (row["state"], row["until"], row["result"]) == ("writing", until, "fail")


def deliver(doc: dict[str, Any], word: str, field: str, until: int) -> dict[str, Any] | None:
    """DOC with the miss report of the window ending UNTIL marked sent, its verdict as it stands; None where no such
    report is owed, or where that window's own fail is still to be verified: publishing it again marks the report too."""
    row = doc.get("scopes", {}).get(word, {}).get(field)
    if not row or until not in row["owed"] or _unverified_fail(row, until):
        return None
    return put(doc, word, field, _settled(row, until))


def settled(doc: dict[str, Any], word: str, field: str, until: int) -> bool:
    """Whether no miss report of the window ending UNTIL is owed, and that one or a later one was delivered."""
    row = doc.get("scopes", {}).get(word, {}).get(field)
    return bool(row and until not in row["owed"] and until <= row["sent_until"])


def delivered(doc: dict[str, Any], word: str, field: str, until: int) -> bool:
    """settled(), and that window's own fail is not left unverified: nothing is left for a `sent` to do."""
    return settled(doc, word, field, until) and not _unverified_fail(doc["scopes"][word][field], until)


def verify(doc: dict[str, Any], word: str, field: str, row: dict[str, Any], now: int) -> dict[str, Any]:
    """DOC with this publication's row `verified`; Held where another took its place (or an older writer dropped it)."""
    cur = doc.get("scopes", {}).get(word, {}).get(field)
    if not cur or cur["id"] != row["id"]:
        raise Held("its receipt changed while it ran")
    return put(doc, word, field, dict(cur, state="verified", at=now))


def _answers(text: str, key: str) -> dict[str, tuple[str, str]]:
    """{host: (value, state)} of `regatta limit get KEY --project WORD`'s TEXT, the value in lower case, as its reader takes
    it: a line set by hand is shown as typed. A row ends with the last change's own
    why, so its state ends at the first ` · last: `."""
    rows = (re.match(r"(\S+)\s+(\S+)\s+(\S+)\s+(.*?) · last: ", line) for line in text.splitlines())
    return {m.group(2).lower(): (m.group(3).lower(), m.group(4)) for m in rows if m and m.group(1) == key}


def unread_hosts(text: str, key: str, word: str, result: str, hosts: list[str]) -> list[str]:
    """The HOSTS that TEXT does not show reading RESULT from their own live line. Such a row says `live (project WORD)`
    and nothing more: every doubt of that verb (a host out of reach, a reader that reads another value or predates the
    key, no checkout to ask) stands after it or in its place."""
    got = _answers(text, key)
    return [h for h in hosts if got.get(h.lower()) != (result, "live (project %s)" % word)]


def reads_fail(text: str, key: str, hosts: list[str]) -> list[str]:
    """The HOSTS whose switch reads fail in TEXT, which may hold rows of hosts that are not live."""
    got = _answers(text, key)
    return [h for h in hosts if got.get(h.lower(), ("", ""))[0] == "fail"]


def own_offs(text: str, key: str, word: str, hosts: list[str]) -> list[str]:
    """The HOSTS whose switch reads off in TEXT by scope WORD's own line, as a published off leaves it."""
    got = _answers(text, key)
    return [h for h in hosts if got.get(h.lower(), ("", ""))[0] == "off" and got[h.lower()][1].startswith("live (project %s)" % word)]


def unwritten(said: list[str], live: list[str]) -> list[str]:
    """`regatta limit set`'s own lines in SAID on a host it did not write, less those naming one of the LIVE hosts: a
    write whose answer was lost reads as unwritten there, and the read-back has just shown it landed. A line that
    quotes an earlier change's why may hold the same words, so the match is on how each line starts. The `--all` line
    names the whole fleet before the hosts it has no road to: those alone are kept."""
    out = []
    for x in said:
        m = re.match(r"(?:regatta limit: )?(could not reach (\S+) |\S+ on (\S+): not written|--all is .*; no road to )", x)
        if m and (m.group(2) or m.group(3) or "").lower() not in [h.lower() for h in live]:
            x = x.replace("regatta limit: ", "", 1)
            out.append((x[x.rindex("no road to "):] if x.startswith("--all is ") else x)[:300])
    return out


def named(text: str, key: str, said: list[str], hosts: list[str]) -> list[str]:
    """Each of HOSTS with why it is not read back: its state in the read-back TEXT, and the write's own lines in SAID on
    it: not written, or written and what is wrong there, which unwritten() leaves out for a live host."""
    got, out = _answers(text, key), []
    for h in hosts:
        value, state = got.get(h.lower(), ("", "no answer"))
        own = r"(?:regatta limit: )?(?:could not reach %s |%s on %s: )" % (re.escape(h), re.escape(key), re.escape(h))
        mine = [x.replace("regatta limit: ", "", 1)[:300] for x in said if re.match(own, x, re.I)]
        out.append("%s (%s)" % (h, "; ".join([("reads %s, %s" % (value, state) if value else state)[:300]] + mine)))
    return out


def dark_hosts(text: str, key: str, hosts: list[str]) -> list[str]:
    """The HOSTS no line can be read back from now: no row, one out of reach, or one whose reader gives no answer. A
    reader that answers another value is not one: the line about to be written may settle it."""
    got = _answers(text, key)
    return [h for h in hosts if got.get(h.lower(), ("?", ""))[0] == "?" or got[h.lower()][1].endswith("; its reader reads nothing")
            or "; " in got[h.lower()][1].split("; its reader reads ")[0]]


def dry_why(view: dict[str, Any], doc: dict[str, Any]) -> str | None:
    """Why the receipts in DOC hold this scope dry beside VIEW (queue_blame.tug_view's, this host's switches), or None.
    A verdict needs its verified receipt, and a receipt needs the switch here to agree. An off by the scope's own line is
    a verdict too: with its receipt went any miss report owed. Two switches off by default disagree with nothing: an
    attended canary runs in a scope too small for a verdict."""
    rows = doc.get("scopes", {}).get(view["word"]) or {}
    for field in ("s1", "s2"):
        row, value = rows.get(field), view[field]
        if value is None:
            return "%s does not read here" % field
        if row is None:
            if value != "off":
                return "%s reads %s with no receipt" % (field, value)
            if field in view.get("own", ()):
                return "%s reads off by the scope's own line with no receipt" % field
        elif row["state"] != "verified":
            return "%s's last publication was not verified" % field
        elif row["result"] != value:
            return "%s reads %s here and its receipt says %s" % (field, value, row["result"])
        elif row["owed"]:
            return "%s's miss report is not delivered yet (window ending %s)" % (field, ", ".join(map(str, row["owed"])))
    if len({r["rollout"] for f, r in rows.items() if f in ("s1", "s2")}) > 1:
        return "the two receipts are of different rollouts"
    return None
