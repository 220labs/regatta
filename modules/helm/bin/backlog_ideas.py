"""Ideas enter as generated fields only. No note words or names cross this boundary."""
import hashlib
import hmac
import json
import math
import os
import re
import time
from pathlib import Path

import backlog as b
import helmlib


def libraries(common):
    sparks = helmlib.peer("sparks")
    if not sparks:
        return None
    lib = Path(sparks).parent.parent / "lib"
    try:
        import common as core
        return tuple(core.load_source("backlog_idea_" + name, str(lib / (name + ".py")))
                     for name in ("proposelib", "startword"))
    except (ImportError, OSError):
        return None


FRESH_DAYS = 14    # an idea nobody was asked about leaves the backlog this long after its note's day
READ_DAYS = 365    # what `sparks acts` is asked for, so an asked, held or answered idea outlives that window


def fresh(day, now):
    """A note's day inside FRESH_DAYS; a row naming no day reads as fresh."""
    return not isinstance(day, str) or day >= time.strftime("%Y-%m-%d", time.localtime(now - FRESH_DAYS * 86400))


def listed(i, state, now):
    """An old idea stays only while the Course holds an ask, a word or a D-number lease on it, its row says more than
    offers nobody answered (an ended kill's next question waits for its turn), or its start stamp owes an ask. The lease is
    what a release or a retired Go leaves, until the next ask (or its fourteen days) comes."""
    row = state.get("ideas", {}).get(i.get("identity"))
    return bool(fresh(i.get("day"), now) or i.get("start")
                or row and (row["state"] != "waiting" or "grant" in row or row["seen"] or row["published"] is not None)
                or any(i["key"] in state[k] for k in ("asked", "words", "numbers")))


def collect(source, rows):
    tools = libraries(helmlib._common())
    if not tools:
        source.states["ideas"] = "sparks absent; ideas unread"
        return
    proposer, parser = tools
    unread, found = 0, []
    for row in rows:
        if not isinstance(row, dict) or row.get("kind") != "note" or not re.fullmatch(
                r"note-[0-9a-f]{12}", str(row.get("id") or "")):
            continue
        proposal = proposer.read_proposal(json.dumps(row.get("proposal")), "", source.fence.reg.get("repos") or {})
        start = parser.parse_stamp(row.get("start"))
        if not proposal:
            # an unstamped note without a proposal is an ordinary one; a refused row or a lost start word is said
            unread += bool((row.get("proposal") or start) and fresh(row.get("day"), time.time()))
            continue
        home = proposal["home"]
        if home and source.fence.out_of_view(home):
            continue  # merely outside the scope being read: no guarded home, and not this scope's idea
        guarded = bool(home and source.fence.key_hidden(home))
        if home and source.selected is not None and home not in source.selected and not guarded:
            continue
        # Keep even a confidential destination's proposal, but no name or identity of that home.
        proposal["home"] = None if guarded else home
        found.append(b.item(home if home and not guarded else "ideas", "idea", row["id"],
            "Idea · " + proposal["kind"], proposal=proposal, start=start, guarded_home=guarded,
            size=proposal["size"], decisions=1, word_why="idea needs Go", day=row.get("day"), identity=identity(row.get("rel"))))
    if unread:
        source.states["ideas"] = "%d ideas unread or without a proposal" % unread
    if found:
        try:
            binding_key()
        except b.ScopeRefused:
            # only ideas are bound by it: the steps, TODO items and bugs still build, and the words wait in the state
            source.states["ideas"] = "unread: the proposal binding key does not read"
            return
    source.ideas_whole = True   # the list answered; a note it could not offer is said above, and its words wait
    source.items.extend(found)


def identity(rel):
    """An idea's own name on this host: a digest of its note's location, which an edit of the body (and so of the key)
    keeps. Not keyed by the binding key, whose loss may retire a Go but never forget a stop; a reader could guess a
    location, so it stays in the local Course state (mode 0600) and public() never projects it."""
    return hashlib.sha256(b"backlog idea\0" + rel.encode("utf-8", "surrogatepass")).hexdigest() \
        if isinstance(rel, str) and rel else None


def binding_key():
    """This host's key for proposal bindings, beside the Course state and never published: without it a reader of the
    board could hash the visible fields with guessed homes and confirm the one the fence redacted. Made once, whole,
    then linked into place; losing it retires every Go, so it is no cache file."""
    p = helmlib._common().CONFIG / "state/helm/backlog-binding-key"
    tmp = p.with_name(".%s.%d.tmp" % (p.name, os.getpid()))
    try:
        if not os.path.lexists(p):
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp.unlink(missing_ok=True)
            with os.fdopen(os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as fh:
                fh.write(os.urandom(32).hex() + "\n")
            try:
                os.link(str(tmp), str(p))
            except FileExistsError:
                pass  # another pass made it first: its key is everyone's
            finally:
                tmp.unlink(missing_ok=True)
        key = p.read_text().strip()
    except (OSError, UnicodeError):
        key = ""
    if not re.fullmatch(r"[0-9a-f]{64}", key):
        raise b.ScopeRefused("helm backlog: the proposal binding key does not read; no idea is bound")
    return bytes.fromhex(key)


def signature(i):
    # public() carries the canonical binding through display redaction. Intake never
    # accepts this field from sparks, so only our own projection can supply it.
    binding = i.get("proposal_binding")
    if isinstance(binding, str) and re.fullmatch(r"[0-9a-f]{64}", binding):
        return binding
    return hmac.new(binding_key(), json.dumps([i.get("proposal"), i.get("guarded_home")],
                                              sort_keys=True).encode(), hashlib.sha256).hexdigest()


def options(i):
    p = i["proposal"]
    return ("go",) + tuple("way:" + w["id"] for w in p["ways"] if w["id"] != p["pick"]) + ("hold", "kill")


def public_proposal(original, scrubbed, proposer):
    """Only reviewed template values survive a fence word collision. Home and free text
    stay scrubbed; preserving canonical labels also keeps the proposal binding stable."""
    for field, allowed in (("kind", proposer.KINDS - {"none"}), ("size", proposer.SIZES), ("pick", proposer.WAYS)):
        value = original.get(field)
        if value is None or isinstance(value, str) and value in allowed:
            scrubbed[field] = value
    held = original.get("held")
    if isinstance(held, list) and all(isinstance(v, str) and v in proposer.HELD for v in held):
        scrubbed["held"] = held[:]
    for before, after in zip(original.get("ways", []), scrubbed.get("ways", [])):
        ident = before.get("id")
        template = proposer.WAYS.get(ident) if isinstance(ident, str) else None
        if not template:
            continue
        after["id"] = ident
        for field, expected in zip(("label", "does", "road"), template):
            if before.get(field) == expected:
                after[field] = expected
        was = getattr(proposer, "WAS", {}).get(ident)  # a note filed under a way's earlier words keeps them
        if was and before.get("does") == was:
            after["does"] = was
        owner = before.get("owner_steps")
        if isinstance(owner, list) and all(isinstance(v, str) and v in proposer.HELD for v in owner):
            after["owner_steps"] = owner[:]


def start_state(i, common, row=None):
    """Advisory failures only; S5 judges the rule and reserves the week under its lock. ROW: the idea's stored row, where it
    has one; a settled row says its own state in place of this one (`answers.show`), so its capture is not judged.
    A road in an inbox is never evidence of attendance. This pass grants no start."""
    start, p, plain = i.get("start"), i["proposal"], False
    why = "waiting for Go"
    if i.get("guarded_home"):
        why = "home is guarded; start held"
    elif start:
        if start["road"] not in ("board", "editor", "memo"):
            why = "capture road is not an own capture"
        elif start["strength"] != "clause":
            why = "start word is not an own clause"
        elif start["when"] == "unparsed":
            why = "start time did not parse"
        elif p["held"] or not p["home"] or not (p["kind"] == "code" and p["size"] in ("docs", "xs", "s", "m")
                or p["kind"] == "question" and p["pick"] == "research"):
            why = "not a plain idea with a known home and size"
        else:
            words, error = common.config_read("helm/backlog-auto-start-cap")
            try:
                cap = float(" ".join(words)) if words else 50.0
                hold = i["est"].get("hold_list_usd")
                if error or not math.isfinite(cap) or cap < 0 or not b._nonneg(hold):
                    raise ValueError
                # the hold prices a build: a question is held by a cap of 0 alone
                plain = cap != 0 and (hold <= cap or p["kind"] != "code")
                why = ("waiting for starter verification and weekly room" if plain
                       else "over auto-start cap: hold $%g, cap $%g" % (hold, cap))
            except (ValueError, TypeError):
                why = "auto-start cap or hold unread; start held"
    # a keyed read each, and for an idea typed on another Mac an ssh call to it: only for an open question nothing above settled
    if plain and start["road"] in ("memo", "editor"):
        if row and (row.get("state") not in ("waiting", "refused") or "grant" in row):
            why = "waiting for Go"
        else:
            from backlog_idea_brief import eligibility
            capture = eligibility(i, common)
            if not capture["eligible"]:
                why = capture["why"]
    i["start_state"] = {"state": "waiting", "when": start["when"] if start else None, "why": why, "amount": None, "asks": 1}
    i["word_why"] = why


def lines(i, asked=False):
    """I's generated rows on the page. ASKED: its Go is a question there, with letters to answer by."""
    p, state = i["proposal"], i.get("start_state") or {}
    ways = "; ".join(w["id"] + ": " + w["label"] + " (" + w["road"] + ")" for w in p["ways"])
    return ["  Proposal: %s; home: %s; pick: %s; ways: %s." % (
                p["kind"], "guarded" if i.get("guarded_home") else p["home"] or "unassigned", p["pick"], ways),
            "  Owner steps: %s." % (", ".join(p["held"]) or "none"),
            "  Start: %s; when: %s; %s%s%s." % (state.get("state", "waiting"), state.get("when") or ("Go" if state.get("asks", 1) else "unread" if state.get("state") == "unread" else "not asked now"),
                state["amount"] + "; " if state.get("amount") else "", i.get("blocked_why") or state.get("why", "waiting for Go"),
                "; answer with its letter, for = recommended holds it" if asked and state.get("asks") else ""),
            "  Estimate: " + b.estimate_line(i.get("est") or {}) + " (prior)."]
