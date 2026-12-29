"""Words for the park listing and skipper asks, shared by redrive's readers.

These format retained observations only; discovery and move authority stay in redrive's guarded proofs.
"""
from __future__ import annotations

import time
from typing import Any

WITHHELD = "(withheld: its text did not pass the scan)"
QUEUE_WORD = " (the queue's word alone: a lander tick or autofinish's sweep may still move this finish by itself)"


def scanner(q: Any, registry: tuple) -> Any:
    """say(text): TEXT as it may be printed (holdcode.park_why), a scope's name as a folder respells it held back too. A
    character a terminal acts on, or that encodes nowhere (a lone surrogate, which JSON may carry), prints as its escape."""
    hc = q.hold_mod()
    words = [q.scope_word(n) for n in q.common.confidential_scopes(reg=registry[0] or {})]

    def say(text: object, limit: int = 300) -> str:
        one = str(text or "").strip()
        if any(hc.scope_named(w, one) for w in words):
            return WITHHELD
        out = hc.park_why(one, WITHHELD, limit, registry) if one else ""
        return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in out)
    return say



def store_said(q: Any, s: Any, say: Any, registry: tuple) -> str:
    """S as the listing names it: a shared store's name is the fleet's or a marker, a confidential scope's folder its marker."""
    if isinstance(s, q.Fleet):
        return s.name
    own = next((n for n in q.common.confidential_scopes(reg=registry[0] or {}) if q.scope_word(n) == s.scope), None)
    said = WITHHELD if own else say(s.name)
    return "local=" + q.scope_hex(own or s.scope) if said == WITHHELD else said



def _when(t: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M %Z", time.localtime(t))



def _deadline(d: dict, at: float, t: float) -> str:
    if d["deadline"] is None:
        return "never: built work is shown, not carded"
    if not d["deadline"]:
        return "at once"
    if not at:
        return "unknown: the park carries no time"
    due = at + d["deadline"]
    return _when(due) + (" (overdue)" if due <= t else "") + (
        "; without a brief it may settle superseded after %s" % _when(at + d["expires"]) if d.get("expires") else "")



def _stays(q: Any, e: dict, park: dict, d: dict, owner: bool) -> str:
    """Why this listing moves nothing: the row's own reason first, then a run that may still be going."""
    why = "it waits for the owner" if owner else d["blocked"] or "%s makes that move, once its proof reads" % d["handler"]
    if d["handler"] == q.hold_mod().ASK_HANDLER:
        askable = e.get("state") == q.PARKED or (d["row"] == "after" and e.get("state") == "queued")
        why = "; ".join(w for w in (d["blocked"], "the park pass moves nothing here: its scope's skipper is asked" if askable else
                                    "its host's sweep has still to park it: its scope's skipper is asked after that") if w)
    elif d["blocked"] and owner:
        why += "; " + d["blocked"]
    if d["blocked"] or d["handler"] == q.hold_mod().ASK_HANDLER:
        why += QUEUE_WORD if e.get("kind") == q.FINISH else ""
    return why + ("; a run of it may still be live" if e.get("running_on") or park.get("live_on") else "")

