"""The tick's classifier (stalls_tick.py's `?` stalls): bin/gate classify at site plan.stall says whether a run the
rules cannot tell is worth a retry. stalls_tick.tick() calls it, and raises every stall it gives no label for.

A key file that cannot be read fails every call alike, so that one failure is the whole tick's: the first ends the
pass, and `classifier-key.json` in the tick's state folder ({"t": the last probe, "error"}; {} once answered) holds
every later pass for KEY_AGAIN, then lets one probe through, until an answer ends the streak. During a probe only an
answer or the key's own error settles anything: a repo that fails for a reason of its own (the gate refuses its
scope, the vendor is down) keeps that reason and its stalls' usual hour, and the next repo is asked. A probe that
settled nothing gives its turn back: the next pass may probe."""
import json
import os

import helmlib
import road_state

SITE = "plan.stall"
AGAIN = 3600            # a classifier that failed is asked again after this, not every tick
KEY_AGAIN = 30 * 60     # an unreadable key: one probe for the whole tick, at most 48 rows a day, over health's floor of 20
KEY_NOTE = "plan.stall: classifier key"   # how each note below starts: `ask poll` prints those to the scheduled tick's log
KEY_SAID = KEY_NOTE + " unreadable — raised unsure stalls; one probe every %d min until an answer" % (KEY_AGAIN // 60)
ASK = "Should this stalled run be started again, fresh from its brief, by an unattended agent?"
LABELS = {
    "yes": "it stopped mid-task — interrupted, an error, a loop it was still in, a check it was still "
           "fixing — and nothing in it waits on a person: a fresh run from the same brief would likely finish",
    "no": "it finished, reported or handed over its result, asked a person something, or stopped on "
          "purpose: running it again would repeat finished work or go past a person",
}
CONTEXT = (
    "Each item is one unattended Claude Code build run that ended without the closing line it is "
    "asked to end with (done, or waiting for the owner). The text is how it ended and the end of its "
    "last reply. A retry costs about $1.85 of plan usage and starts the step from its written brief "
    "with the branch as the earlier run left it.")


def key_path():
    return helmlib.tick_state_dir() / "classifier-key.json"


def key_streak():
    """The key's streak, which survives tick processes; an absent or torn record is none."""
    try:
        d = json.loads(key_path().read_text())
    except (OSError, ValueError, RecursionError):
        return None
    if (isinstance(d, dict) and isinstance(d.get("t"), (int, float)) and not isinstance(d["t"], bool)
            and 0 <= d["t"] < float("inf") and isinstance(d.get("error"), str) and d["error"]):
        return d
    return None


def key_hold(t):
    """The answer every unsure stall gets while the streak's last probe is under KEY_AGAIN old, else None. A clock
    set back a little still holds; a stamp further ahead than that was a wrong clock's, and is probed."""
    key = key_streak()
    return key_failed(key) if key and abs(t - key["t"]) < KEY_AGAIN else None


def key_failed(key):
    return {"error": key["error"], "key_unreadable": True}


def raise_why(answer):
    """Why a stall with no label is raised: the same words whether it was asked or the hold skipped it."""
    return "the classifier failed (%s) — raised; asked again after %d min" % (
        answer["error"], (KEY_AGAIN if answer.get("key_unreadable") else AGAIN) // 60)


def save(key, notes):
    """The streak to disk. A folder that takes no write costs the backoff between passes, never the pass."""
    try:
        road_state.write_json(key_path(), key)
    except OSError as e:
        line = KEY_NOTE + " backoff not saved (%s)" % (e.strerror or e.__class__.__name__)
        if line not in notes:
            notes.append(line)


def _source(s):
    """Keep the original data source; only bin/jev names it. The short repo remains a separate veto."""
    src = s.get("repo_path") or (s.get("dispatch") or {}).get("repo") or s.get("repo") or "?"
    return os.fsdecode(src) if isinstance(src, (str, os.PathLike)) else str(src)


def classify(items, t, load, notes):
    """{ident: {"label": retry | raise, "p", "provider", "model"} | {"error": …, "key_unreadable"?}} for unsure stalls,
    through bin/gate classify (one call per source and previous repo claim: the source decides the vendor
    rules). Never a model called directly (AGENTS.md); never a guarded repo's text (stalls.py reads
    none, and the gate refuses one without the owner's quote). LOAD is the tick's module loader; NOTES takes a line
    where a streak starts."""
    if not items:
        return {}
    held = key_hold(t)
    if held:
        return {i: held for i, _ in items}
    before = key = key_streak()
    if key:
        save(dict(key, t=t), notes)   # the probe is taken before the call: a cut process must not invite one every pass
    try:
        gate = load("gate_for_tick", helmlib.peer("gate"))
    except Exception as e:
        if before:
            save(before, notes)
        return {i: {"error": "bin/gate did not load (%s)" % e} for i, _ in items}
    out = {}
    by_source = {}
    for i, s in items:
        by_source.setdefault((_source(s), s.get("repo") or "?"), []).append((i, s))
    for (source, repo), group in sorted(by_source.items()):
        ids = {"u%d" % n: (i, s) for n, (i, s) in enumerate(group)}
        texts = {k: "Topic %s, repo %s. How it ended: %s. The end of its last reply: %s" % (
            s.get("topic"), repo, s.get("end_reason") or "no end recorded", (s.get("reply") or "(none read)").strip())
            for k, (i, s) in ids.items()}
        try:
            r = gate.classify(SITE, texts, ASK, LABELS, context=CONTEXT, source=source, prior=repo,
                              registered_path=any(s.get("repo_path") or (s.get("dispatch") or {}).get("repo")
                                                  for _, s in group), caller="helm tick", timeout=120)
            error = "the %s row is off" % SITE if r is None else None
        except Exception as e:   # GateOff, GateError, a vendor down: fail closed — raised, asked again later
            error = "%s: %s" % (e.__class__.__name__, str(e)[:160])
            if "unreadable:" in str(e) and not str(e).startswith(SITE + ": refused:"):
                # jev's key: no other group can fare better. A refusal's label is never a key outage.
                if not key:
                    notes.append(KEY_SAID)
                key = {"t": t, "error": error}
                save(key, notes)
                out.update({i: key_failed(key) for i, _ in items if i not in out})
                break
        if error:
            out.update({i: {"error": error} for i, _ in ids.values()})
            continue
        for k, (i, s) in ids.items():
            got = (r.get("items") or {}).get(k) or {}
            if got.get("label") not in LABELS:
                out[i] = {"error": "no label for this item"}
                continue
            out[i] = {"label": "retry" if got["label"] == "yes" else "raise", "p": got.get("p"),
                      "provider": r.get("provider"), "model": r.get("model")}
            if key:
                key = None   # an answer ends the streak
                save({}, notes)
    if before and key is before:   # neither an answer nor the key's error: this pass says nothing about the key
        save(before, notes)
    return out
