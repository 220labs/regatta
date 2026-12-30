"""burst_notices — what Google's budget notices say each billing account has really spent, folded into one saved record
(docs/spend-guard-s2-redo-2026-12-22.md, S7). Pure: a pulled batch, the policy and the saved record go in, the record to
save and the deliveries to acknowledge come out. Nothing here pulls, saves or acknowledges. burst_decode checks a saved record with it; no command folds yet.

The record, for the guard's state:
  accounts.A, .B    reading  the newest net figure of its own month {net_usd, published_at, interval_start}, or None
                    trip     a net above zero, the newest of the latest month, `at` when this host folded the first: {at,
                             net_usd, published_at, interval_start}, or None: rearm() alone clears it
                    after    the recovery boundary (epoch s), or None: a notice published by then, or of a month before
                             it, counts for nothing
  faults            {"A", "B" or "*" (no telling whose): {at, code}}: a notice that was refused, dated by its publication
  seen              [[scope, message id, accepted]], the last SEEN of them
empty() starts one, once, when an attended arm adopts the guard. A record that is missing or does not read is never
taken for an empty one: fold() then acknowledges nothing, standing() and rearm() answer None.

The caller saves fold()'s record before it acknowledges anything. A delivery repeated because that save or the
acknowledgement failed changes no limit: a reading, a trip or a fault moves by publication time, never by arrival. Two
dates are of an arrival: a trip's `at`, for display alone, which a failed save moves to the next delivery, and a refused
notice's whose publication time does not read, the first one where it has an id."""
import base64
import copy
import datetime as dt
import json
import re
import zoneinfo

import burst as rule

ACCOUNTS = ("A", "B")
COVER_S = 86400    # a reading says what an account has spent for this long after its publication
SKEW_S = 300       # a publication this far ahead of this host's clock still reads
SEEN = 256
LAST = 253402214400   # 9999-12-31T00:00Z: _day() converts every time before it
TIME = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})(?:\.([0-9]{1,9}))?(Z|[+-][0-9]{2}:[0-9]{2})")


def empty():
    return {"accounts": {a: {"reading": None, "trip": None, "after": None} for a in ACCOUNTS}, "faults": {}, "seen": []}


def _time(x):
    """Epoch seconds of an RFC 3339 time, its fraction cut to what every Python here parses; else None."""
    m = TIME.fullmatch(x) if isinstance(x, str) else None
    t = rule.stamp("%s.%s%s" % (m[1], (m[2] or "")[:6].ljust(6, "0"), m[3])) if m else None
    return t if t is not None and t > 0 else None


def _day(t):
    """(year, month, day) of T where Google's billing months turn: Pacific time."""
    d = dt.datetime.fromtimestamp(t, zoneinfo.ZoneInfo("America/Los_Angeles"))
    return d.year, d.month, d.day


def _reads(saved):
    """Whether SAVED is a whole record."""
    def shaped(x, *keys):
        return isinstance(x, dict) and set(x) == set(keys)

    def when(t):
        return rule.number(t) and 0 < t < LAST

    def figures(x, *more):
        return x is None or (shaped(x, "net_usd", "published_at", "interval_start", *more) and rule.number(x["net_usd"])
                             and all(when(x[k]) for k in ("published_at", "interval_start") + more))
    return (shaped(saved, "accounts", "faults", "seen") and shaped(saved["accounts"], *ACCOUNTS)
            and all(shaped(a, "reading", "trip", "after") and figures(a["reading"]) and figures(a["trip"], "at")
                    and (a["after"] is None or when(a["after"])) for a in saved["accounts"].values())
            and isinstance(saved["faults"], dict)
            and all(k in ACCOUNTS + ("*",) and shaped(f, "at", "code") and rule.number(f["at"]) and isinstance(f["code"], str)
                    for k, f in saved["faults"].items())
            and isinstance(saved["seen"], list) and all(isinstance(s, list) and len(s) == 3 for s in saved["seen"]))


def _newer(new, old):
    """Whether the figures NEW are later than OLD: of a later month, then published later, the higher net of one instant
    winning. So whenever any charge counts after a recovery boundary, the one a trip holds does."""
    def order(x):
        return _day(x["interval_start"])[:2], x["published_at"], x["net_usd"], x["interval_start"]
    return old is None or order(new) > order(old)


def _counts(figures, after):
    """Whether FIGURES lie past the recovery boundary AFTER: published later, and of its month or a later one."""
    return after is None or (
        figures["published_at"] > after and _day(figures["interval_start"])[:2] >= _day(after)[:2])


def pairs(policy, arm):
    """{account: (billing account, budget)} a notice may name: the recorded pair, while the policy (burst_policy.read()'s
    answer) still names that billing account. With no record that reads, or no guard, none. A budget the policy changed
    counts only once `burst arm` records it, and until then the recorded one does, so a budget nobody verified reports no
    zero. An account whose entry does not read has no pair: its notices are then of no known account."""
    if policy["mode"] == "legacy" or {"map-unread", "map-unverified"} & {code for code, _ in policy["why"]}:
        return {}
    recorded = arm["guard"]["map"]["accounts"]
    return {a: tuple(recorded[a]) for a in ACCOUNTS if policy["accounts"][a]["billing_account_id"] == recorded[a][0]}


def _judge(msg, known, now):
    """(scope, publication, figures, code) of one Pub/Sub message. FIGURES is None where it gives none, and CODE says why:
    `forecast` for one that only forecasts, any other for one refused. It names no topic or subscription, so the pull
    vouches for the source."""
    attrs = msg.get("attributes") if isinstance(msg.get("attributes"), dict) else {}
    scope = next((a for a, pair in known.items() if pair[0] == attrs.get("billingAccountId")), "*")
    published = _time(msg.get("publishTime"))
    if published is None or published > now + SKEW_S:
        return scope, published, None, "publish-time"   # one ahead of the clock keeps its date: no older zero clears it
    if scope == "*" or attrs.get("budgetId") != known[scope][1]:
        return scope, published, None, "identity"
    if attrs.get("schemaVersion") != "1.0":
        return scope, published, None, "schema"
    if not isinstance(msg.get("messageId"), str) or not msg["messageId"]:
        return scope, published, None, "message-id"
    try:
        data = msg.get("data").translate({ord("-"): "+", ord("_"): "/"})   # gcloud prints the URL-safe alphabet
        body = json.loads(base64.b64decode(data, validate=True).decode("utf-8"))
    except (AttributeError, TypeError, ValueError, RecursionError):   # binascii's, the decoder's and json's are ValueErrors
        body = None
    if not isinstance(body, dict):
        return scope, published, None, "data"
    if body.get("currencyCode") != "USD":
        return scope, published, None, "currency"
    start, net = _time(body.get("costIntervalStart")), body.get("costAmount")
    if start is None or start > published:
        return scope, published, None, "interval"
    if net is None and rule.number(body.get("forecastThresholdExceeded")):
        return scope, published, None, "forecast"
    if not rule.number(net):
        return scope, published, None, "cost"
    return scope, published, {"net_usd": float(net), "published_at": published, "interval_start": start}, None


def fold(items, known, saved, now):
    """Fold ITEMS, the `receivedMessages` of one pull, into a copy of SAVED. KNOWN is pairs()'s answer. Returns
      state     the record to save, None where SAVED does not read
      ack       the ackId of every delivery, refused ones too, to acknowledge once `state` is saved
      refused   [(scope, code)]     what raised a fault, for an alarm
      ignored   [(account, code)]   what read and covers nothing: `forecast`, `before-recovery`, `other-month`
    The order of a batch changes nothing. An account KNOWN leaves out has its deliveries refused as nobody's, a charge too:
    the caller holds those back and leaves them unacknowledged."""
    out = {"state": None, "ack": [], "refused": [], "ignored": []}
    if not _reads(saved):
        return out
    out["state"] = state = copy.deepcopy(saved)
    for item in items:
        item = item if isinstance(item, dict) else {}
        msg = item["message"] if isinstance(item.get("message"), dict) else {}
        if isinstance(item.get("ackId"), str) and item["ackId"] and item["ackId"] not in out["ack"]:
            out["ack"].append(item["ackId"])
        scope, published, got, code = _judge(msg, known, now)
        accepted = got is not None or code == "forecast"
        account = state["accounts"].get(scope)
        if got:
            if not _counts(got, account["after"]):
                got, code = None, "before-recovery"
            elif got["net_usd"] > 0:   # before the ids: no repeat and no late arrival hides a charge
                old = account["trip"]
                if _newer(got, old):
                    account["trip"] = dict(got, at=old["at"] if old else now)
        mid = msg.get("messageId")
        key = [scope, mid, accepted]   # an id is one topic's, so two accounts may share one
        if isinstance(mid, str) and mid:
            if key in state["seen"]:
                continue
            state["seen"].append(key)
        if not accepted:
            at, old = now if published is None else published, state["faults"].get(scope)
            if old is None or (at, code) > (old["at"], old["code"]):
                state["faults"][scope] = {"at": at, "code": code}
            out["refused"].append((scope, code))
        elif got and _day(got["interval_start"]) != _day(published)[:2] + (1,):
            out["ignored"].append((scope, "other-month"))   # an old month's zero, or a budget that is not monthly
        elif got:
            if _newer(got, account["reading"]):
                account["reading"] = got
        else:
            out["ignored"].append((scope, code))
    state["seen"] = state["seen"][-SEEN:]
    for scope, fault in list(state["faults"].items()):   # one of no known account waits for both
        read = [state["accounts"][a]["reading"] for a in (ACCOUNTS if scope == "*" else (scope,))]
        if all(r and r["published_at"] > fault["at"] for r in read):
            del state["faults"][scope]
    return out


def standing(saved, now):
    """What the record means for each account NOW: {account: {limit, reasons, net_usd, net_observed_at, covered_until}},
    LIMIT `stop` on a trip, `drain` on a refused notice or with no reading of the last 24 hours, else `run`. A reading
    dated ahead of NOW, by a clock that stepped back, covers nothing. None where the record does not read."""
    if not _reads(saved):
        return None
    out = {}
    for a in ACCOUNTS:
        reading, trip = saved["accounts"][a]["reading"], saved["accounts"][a]["trip"]
        until = reading["published_at"] + COVER_S if reading else None
        reasons = (["net-positive"] if trip else []) + (["notice-refused"] if {a, "*"} & set(saved["faults"]) else []) + (
            ["net-uncovered"] if until is None or not until - COVER_S - SKEW_S <= now <= until else [])
        out[a] = {"limit": "stop" if trip else "drain" if reasons else "run", "reasons": reasons,
                  "net_usd": reading["net_usd"] if reading else None,
                  "net_observed_at": reading["published_at"] if reading else None, "covered_until": until}
    return out


def rearm(saved, accounts, at, now):
    """The record after a person reconciled ACCOUNTS up to AT and armed again: what was published by AT, or is of a month
    before AT's, counts no more. Every reading goes, whatever its date (the pair it came from may have changed), so each
    account drains until its next notice reads zero or less. A trip past AT was not reconciled and stays: the account then
    still reads `stop`. A fault stays until a newer notice clears it. None where SAVED does not read; ValueError where AT
    is no time or is ahead of NOW, since a boundary never moves back."""
    if not rule.number(at) or not 0 < at <= now:
        raise ValueError("the time reconciled up to: epoch seconds, not ahead of now")
    if not _reads(saved):
        return None
    state = copy.deepcopy(saved)
    for a in accounts:
        old = state["accounts"][a]
        after = max(at, old["after"] or at)
        state["accounts"][a] = {"reading": None, "after": after,
                                "trip": old["trip"] if old["trip"] and _counts(old["trip"], after) else None}
    return state
