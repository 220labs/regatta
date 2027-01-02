#!/usr/bin/env python3
"""weekly-run's half of a claim on the week's entry in the cycle store (evolve-any-node S3; the store: wharf-runs'
`dispatch-queue cycles`). Stdlib, 3.9. weekly-run alone calls it:

    pass_claim.py VERB --hooks DIR --tool DISPATCH-QUEUE --scope S --cycle C ...
      past [--again]                    which receipts of the week are of ends a hand reopened, for scope-pass's --past; and
                                        `right` (--again puts that end right), `whole` (a complete pass stood), both as
                                        `right-whole`, or `open`
      take --claim ID --proof WORD [--sha256 H] [--receipt-id H] [--again]   a hand start's claim: the entry put where absent, reopened first with --again
      hold --claim ID                   is a claim still this start's own? A beat, then `cycles mine`
      keep --claim ID --parent PID --for S       a beat every ten minutes while PID lives, S seconds at most
      end --claim ID --receipt WORD [--sha256 H] [--receipt-id H] [--manifest H] [--baseline H]
      free --claim ID --why=TEXT [--wait S]
      pin --sha256 H --receipt-id H     persist a canonical receipt_id onto a legacy held end before any write

One line on stdout, `<word><tab><text>`, and the store's exits: 0 it is so, 3 a clean no, 4 it could not be told. An answer
that was lost is asked again with the same id, so no start claims twice."""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time

BEAT_S = int(os.environ.get("WEEKLY_BEAT_S") or 600)
PAUSE_S = float(os.environ.get("WEEKLY_CLAIM_PAUSE_S") or 5)
ASKS = 3
RIGHT = ("held", "leaked", "failed", "none")   # ends that --again puts right: a whole receipt found since is enough
HEX64 = re.compile(r"[0-9a-f]{64}")


class Unread(Exception):
    """The store, or the slot, could not be read: nothing starts on a guess."""


def ask(a, verb, *more, env=None):
    """(exit, answer) of one verb. Exit 4 is asked again: `unsure` may have landed, and the same id reads it back."""
    said = {}
    for n in range(ASKS):
        if n:
            time.sleep(PAUSE_S)
        try:
            r = subprocess.run([a.tool, "cycles", verb, "--job", "pass." + a.scope, "--cycle", a.cycle, *more],
                               capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=300, env=env)
        except (OSError, subprocess.SubprocessError) as e:
            said = {"why": "dispatch-queue cycles did not run (%s)" % type(e).__name__}
            continue
        try:
            said = json.loads(([x for x in r.stdout.splitlines() if x.startswith("{")] or ["{}"])[-1])
        except ValueError:
            said = {}
        if r.returncode in (0, 3) and said:
            return r.returncode, said
        if r.returncode == 2:   # the arguments, or a verb this caller may not run: no second asking changes it
            return 2, {"why": (r.stderr.strip().splitlines() or ["dispatch-queue cycles %s was refused" % verb])[-1]}
        said = said or {"why": "dispatch-queue cycles %s ended %d with no answer" % (verb, r.returncode)}
    return 4, said


def entry(a):
    rc, e = ask(a, "show")
    if rc not in (0, 3):
        raise Unread("the cycle store does not answer: %s" % e.get("why", "no reason given"))
    return e if rc == 0 else None


def told(e):
    """The entry in words: its holder's host, or its end's word and reason; never a claim's id."""
    if not e:
        return "no entry yet"
    if e["state"] == "claimed":
        return "claimed on %s" % e["claim"]["host"]
    x = e.get("end") or {}
    return "ended %s%s" % (x.get("receipt"), " (%s)" % x["why"] if x.get("why") else "") if e["state"] == "ended" else e["state"]


def _past_token(x):
    """The --past token for an end X: held ends carry their canonical receipt_id when persisted."""
    r, sha, rid = x.get("receipt"), x.get("sha256"), x.get("receipt_id")
    if not (isinstance(r, str) and isinstance(sha, str) and HEX64.fullmatch(sha)):
        return None
    if r == "held" and isinstance(rid, str) and HEX64.fullmatch(rid):
        return "held:%s:%s" % (sha, rid)
    return "%s:%s" % (r, sha)


def past(a):
    import pass_slot
    if pass_slot.pass_slot() is None:
        raise Unread("aurora/pass-slot is not set, and nothing on the queue road runs without it")
    e = entry(a) or {}
    reopened = [x for x in e.get("ends", ()) if isinstance(x, dict)]
    legacy_reopened = [x for x in reopened if x.get("receipt") == "held" and x.get("sha256") and not x.get("receipt_id")]
    # an ended week that nobody reopens has no attempt to recover, and a held exclusion hides no complete receipt
    if legacy_reopened and not (e.get("state") == "queued" and not e.get("tries")) and not (e.get("state") == "ended" and not a.again):
        raise Unread("a reopened held receipt lacks its canonical receipt_id after an attempt has started; refusing to reconstruct exclusions")
    again = a.again and e.get("state") == "ended"
    if again and skipped(e) and isinstance(e.get("end"), dict) and e["end"].get("receipt") == "held" \
            and e["end"].get("sha256") and not e["end"].get("receipt_id"):
        return 3, "skipped", "this host is on the week's skip list, and its end stands"
    ends = list(reopened)
    if again and isinstance(e.get("end"), dict):
        ends.append(e["end"])
    legacy = [x["sha256"] for x in ends if x.get("receipt") == "held" and x.get("sha256") and not x.get("receipt_id")]
    if len(legacy) != len(set(legacy)):
        raise Unread("multiple legacy held ends share one text hash; refusing to guess their receipt identities")
    seen = [tok for x in ends for tok in (_past_token(x),) if tok]
    words = (["right"] if again and ends[-1].get("receipt") in RIGHT else []) \
        + (["whole"] if any(x.get("receipt") == "complete" for x in ends) else [])
    return 0, "-".join(words) or "open", " ".join(dict.fromkeys(seen)) + "\t" + told(e)


def skipped(e):
    """Is this host on the entry's skip list? Its name as dispatch-queue writes it there."""
    import common
    host = os.environ.get("DISPATCH_HOST") or common.host_name() or ""
    return re.sub(r"[^a-z0-9._-]", "_", host.lower()) in e.get("skip", ())


def take(a):
    import pass_slot
    e = entry(a)
    if e and e["state"] == "ended" and a.again and skipped(e):   # before the reopening: the claim would be refused after it
        return 3, "skipped", "this host is on the week's skip list, and its end stands"
    if e and e["state"] == "ended" and a.again:
        env = dict(os.environ)
        if not a.caller_run:   # weekly-run has named its job by now; the store asks whose word this is, and that is its caller's
            env.pop("WEEKLY_RUN", None)
        rc, said = ask(a, "reopen", "--why=WEEKLY_AGAIN=1", env=env)
        if rc not in (0, 3):
            return 4, "refused", "the entry could not be reopened: %s" % said.get("why", "no reason given")
        if rc == 3 and said.get("result") != "not-ended":   # `not-ended`: an answer lost, and it is open
            closed = said.get("result") == "closed"
            return 3, said.get("result", "refused"), ("the week's close has passed, and nothing reopens its entry: " if closed else "") + told(e)
    if not e:
        at = {k: v.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") for k, v in pass_slot.instants(a.cycle).items()}
        rc, said = ask(a, "put", *[w for k in ("due", "close", "deadline") for w in ("--" + k, at[k])])
        if rc != 0:
            return 4, "unread", "the week's entry could not be put: %s" % said.get("why", said.get("result"))
    rc, said = ask(a, "claim", "--hand", "--claim", a.claim, "--proof", a.proof, *hashes(a))
    word = said.get("result", "refused")
    if rc == 0:
        return 0, "claimed", ""
    if rc == 3 and word == "busy":
        return 3, word, "claimed on %s" % said.get("host")
    if rc == 3 and word == "ended":
        x = said.get("end") or {}
        return 3, "ended-" + str(x.get("receipt")), "ended %s%s" % (x.get("receipt"), " (%s)" % x["why"] if x.get("why") else "")
    return 4 if rc == 2 else rc, word, said.get("why") or word


def hold(a):
    rc, said = ask(a, "beat", "--claim", a.claim)   # first: a lease that ran out under a sleeping host is its own again
    if rc == 0:
        rc, said = ask(a, "mine", "--claim", a.claim)
    seen = {"state": said.get("state"), "claim": said, "end": said.get("end")} if said.get("state") else None
    return 4 if rc == 2 else rc, said.get("result", "refused"), said.get("why") or told(seen)


def keep(a):
    until, beat = time.monotonic() + a.limit, time.monotonic() + BEAT_S
    while os.getppid() == a.parent and time.monotonic() < until:
        time.sleep(min(2, BEAT_S))
        if time.monotonic() < beat:
            continue
        beat = time.monotonic() + BEAT_S
        rc, said = ask(a, "beat", "--claim", a.claim)
        if rc == 3:
            print("== claim: no longer this start's (%s)" % (said.get("why") or "another holds the week"), flush=True)
            break
        if rc:
            print("== claim: a beat was not answered (%s)" % said.get("why", rc), flush=True)
    return 0, "== claim: no beat after this", ""


def hashes(a):
    return [w for k in ("sha256", "manifest", "baseline", "receipt_id") if getattr(a, k)
            for w in ("--" + k.replace("_", "-"), getattr(a, k))]


def pin(a):
    rc, said = ask(a, "pin", "--sha256", a.sha256, "--receipt-id", a.receipt_id)
    return 4 if rc == 2 else rc, said.get("result", "refused"), said.get("why", "")


def end(a):
    rc, said = ask(a, "end", "--claim", a.claim, "--receipt", a.receipt, *hashes(a))
    return 4 if rc == 2 else rc, said.get("result", "refused"), said.get("why", "")


def free(a):
    why = ", ".join(x.strip() for x in a.why.splitlines() if x.strip())
    rc, said = ask(a, "free", "--claim", a.claim, "--why=" + why, "--wait", str(a.wait))
    return 4 if rc == 2 else rc, said.get("result", "refused"), said.get("why", "")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("verb", choices=("past", "take", "hold", "keep", "end", "free", "pin"))
    for f in ("--hooks", "--scope", "--cycle"):
        p.add_argument(f, required=True)
    p.add_argument("--tool", default="")
    for f in ("--claim", "--proof", "--receipt", "--sha256", "--receipt-id", "--manifest", "--baseline", "--why", "--caller-run"):
        p.add_argument(f, default="")
    p.add_argument("--again", action="store_true")
    p.add_argument("--parent", type=int)
    p.add_argument("--for", type=int, default=0, dest="limit")
    p.add_argument("--wait", type=int, default=600)
    a = p.parse_args()
    sys.path.insert(0, a.hooks)   # cq: path-load the core, whose place only weekly-run knows
    try:
        if not a.tool:
            raise Unread("wharf-runs' dispatch-queue is not installed")
        rc, word, text = globals()[a.verb](a)
    except (Unread, ValueError, ImportError) as e:   # ValueError: pass_slot's SlotError
        rc, word, text = 4, "unread", " ".join(str(e).split())
    print("%s\t%s" % (word, text))
    return rc


if __name__ == "__main__":
    sys.exit(main())
