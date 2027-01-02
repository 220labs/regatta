#!/usr/bin/env python3
"""The stalls bench: each stall helm's tick raised unsure, with plan.stall's prediction and what happened next.

    score.py [--stalls FILE ...] [--moves FILE ...] [--min-labelled 30] [--json]

While plan.stall runs in shadow (CLASSIFY_SHADOW in helm's bin/stalls_tick.py) the tick asks the classifier about every
run its rules cannot tell, raises that stall whatever the answer, and logs the answer on the raise line. This lists
those stalls, once each, from the tick's log (`STALLS_LOG`, else the tick's own path) or from `--stalls` files, one
or more hosts' logs. A stall whose classifier failed is listed with no prediction; a raise nobody asked the
classifier about is no unsure stall and is left out. Only a stall raised because of the shadow is scored: a rule's raise or a
failed ask's may carry an answer too, and an armed tick would have raised those just the same.

What happened next comes from the bench's archive of the fleet queue's `put` and `depart` moves (`STALLS_ARCHIVE`, else
bench/stalls/moves.jsonl in the core's log dir; lighthouse's health fills it daily) or from `--moves` files, and from
the later stall lines, on the stall's repo and branch:

  retried_and_landed   landed after a build was put again, its brief proved the same
  landed_without_reput landed with no build put since (its finish alone is none): the work was done, a retry not needed
  landed_after_reput   landed after a build was put again, with no proof of the same brief: counted as a retry once
                       and left out once
  reworked             a later line of a run on another brief (a skip too), before its `depart` row or with no end seen
  dropped              cancelled, and nothing put in its place
  unlabelled           no end seen, or none that can be told: no `proof`, no `put` row naming the repo, two repos fit, or a
                       landing with no build put seen on a stall older than the archive's first row

The queue keeps a landed or cancelled entry 7 days before its `depart` row, so a label comes that much later. A log
that cannot be read is said on stderr and exits 2, never read as no stalls; an archive not written yet is said and
labels nothing from the queue. Each reading needs 30 labelled Jev predictions before scoring against raising everything; no
model requests or live writes are made. S10's owner-run key sync is the live prerequisite. Stdlib, Python 3.9.
"""
import argparse
import collections
import json
import os
from pathlib import Path
import random
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # cq: path-load resolves module _regatta
import _regatta  # noqa: E402  the core: the data folder the archive is in

OUTCOMES = ("retried_and_landed", "landed_after_reput", "landed_without_reput", "reworked", "dropped", "unlabelled")
MIN_LABELLED = 30
THRESHOLDS = (0.5, 0.6, 0.7, 0.8, 0.9)
SHADOW_WHY = "plan.stall is in shadow (classifier said "   # stalls_tick.py's decide(): the raise an armed tick might not make


def _default_stalls():
    """The log the tick writes: stalls_tick.py's log_path()."""
    return Path(os.environ.get("STALLS_LOG") or Path.home() / "Library" / "Logs" / "claude-weekly" / "stalls.jsonl")


def _default_moves():
    """The archive health writes: stalls_archive.py's own path."""
    return Path(os.environ.get("STALLS_ARCHIVE") or Path(_regatta.data("stalls")) / "moves.jsonl")


def _parse_records_text(text):
    """The dicts of a JSON Lines text, or of one JSON array; a torn line is skipped. Raises ValueError on a text
    that is neither: a broken array, or lines with no record among them."""
    if text.lstrip().startswith("["):
        return [r for r in json.loads(text) if isinstance(r, dict)]
    rows = []
    for line in text.splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    rows = [r for r in rows if isinstance(r, dict)]
    if text.strip() and not rows:
        raise ValueError("no JSON record in it")
    return rows


def _read_records(path):
    """The dicts of a JSON Lines or JSON array file. Raises OSError or ValueError where it cannot."""
    return _parse_records_text(Path(path).read_text(encoding="utf-8", errors="replace"))


def _repo_name(raw):
    """A repo's leaf in lower case, from a name, a registry key or a path; "" for none."""
    return os.path.basename(str(raw or "").strip().rstrip("/")).lower()


def _ident(ln):
    """One stall: its key and the run it was judged on, as the tick's own ident()."""
    return json.dumps([ln.get("key_kind"), ln.get("key"), ln.get("run")], sort_keys=True)


def _key_str(ln):
    return json.dumps(ln.get("key"), sort_keys=True)


def _brief_blob(ln):
    """The brief's blob in a step's key, [host, repo, topic, blob]; None for another kind of key."""
    k = ln.get("key")
    return k[3] if ln.get("key_kind") == "step" and isinstance(k, list) and len(k) >= 4 else None


def extract_raised(stalls_lines):
    """Each raised unsure stall once, by its first shadow raise, else its first unsure one, oldest first. `classifier` is the
    first answer on its lines (a stall may be asked while it waits and raised later), or None when every ask failed;
    `shadow` says whether the shadow alone raised it, which is what the scores compare."""
    answers, asked, first, shadow = {}, set(), {}, {}
    for ln in sorted(stalls_lines, key=lambda x: x.get("t") or 0):   # several hosts' logs come one after another
        i = _ident(ln)
        if isinstance(ln.get("classifier"), dict):
            answers.setdefault(i, ln["classifier"])
            asked.add(i)
        elif ln.get("classifier_error"):
            asked.add(i)
        if ln.get("action") == "raise" and ln.get("class") is None:   # a class is a rule's raise, on the same run
            first.setdefault(i, ln)
            if str(ln.get("why") or "").startswith(SHADOW_WHY):
                shadow.setdefault(i, ln)
    first.update(shadow)
    out = [dict({k: ln.get(k) for k in ("host", "repo", "branch", "topic", "tip", "run", "key")},
                ident=i, t=ln.get("t") or 0, repo_name=_repo_name(ln.get("repo")), key_str=_key_str(ln),
                brief_blob=_brief_blob(ln), classifier=answers.get(i), shadow=i in shadow)
           for i, ln in first.items() if i in asked]
    return sorted(out, key=lambda s: (s["t"], s["ident"]))


def _road(row):
    """How a departed entry ended (landed, cancelled, superseded, transferred), or None where it carries no proof."""
    return row["proof"].get("road") if isinstance(row.get("proof"), dict) else None


def _full_name(row):
    return str(row.get("repo") or "").strip().rstrip("/").lower()


def _fits(name, full):
    """Whether NAME can be the repo FULL: the same name, or its leaf alone."""
    return bool(name) and (name == full or name == _repo_name(full))


def _branch_moves(stall, moves):
    """The put and depart rows of the stall's repo and branch after it, oldest first, a put before a depart of the
    same second. A depart names no repo: its entry's put does, whenever that was, and one with no put is left out. The
    tick logs a repo's leaf alone, so where two repos fit it on this branch, no row is known to be the stall's."""
    name = _full_name(stall)
    repos = {r["id"]: _full_name(r) for r in moves if r.get("move") == "put" and r.get("id") and stall["branch"]
             and r.get("branch") == stall["branch"] and _fits(name, _full_name(r))}
    if len(set(repos.values())) != 1:
        return []
    after = [r for r in moves if r.get("id") in repos and r.get("move") in ("put", "depart") and (r.get("at") or 0) > stall["t"]]
    return sorted(after, key=lambda r: (r["at"], r["move"] == "depart"))


def label_stall(stall, stalls_lines, moves):
    """What happened next to one raised stall, one of OUTCOMES, from the stall lines and the queue's moves after it."""
    rows = _branch_moves(stall, moves)
    # its end: the first landing, or a cancel nothing was put in place of (most cancelled entries are put again)
    end = next((r for r in rows if r["move"] == "depart" and (
        _road(r) == "landed" or (_road(r) == "cancelled" and r.get("action") == "removed"))), None)
    until = end["at"] if end else float("inf")
    name = _full_name(stall)
    later = [ln for ln in stalls_lines if stall["t"] < (ln.get("t") or 0) < until and stall["branch"]
             and ln.get("branch") == stall["branch"] and _ident(ln) != stall["ident"]
             and (_fits(name, _full_name(ln)) or _fits(_full_name(ln), name))]
    blob = stall["brief_blob"]
    if end and _road(end) == "cancelled":
        return "dropped"
    if blob and any(_brief_blob(ln) not in (None, blob) for ln in later):
        return "reworked"
    if not end:
        return "unlabelled"
    puts = {r["id"] for r in rows if r["move"] == "put"}
    # a line's `t` is when a tick logged it, so an older run's may come late: one seen by the stall, or only skipped, is none
    seen = {_ident(ln) for ln in stalls_lines if (ln.get("t") or 0) <= stall["t"]}
    same = max(((ln.get("t") or 0) for ln in later if blob and _brief_blob(ln) == blob
                and ln.get("action") != "skip" and _ident(ln) not in seen), default=0)
    reput = bool(same)   # another run on this brief stalled too: the step was started again, whatever the archive holds
    for r in rows:
        if r["move"] == "put":   # a finish is its landing; a build put at the commit it stalled on has the same brief
            build = r.get("kind") != "finish"
            again = build and not (stall["tip"] and r.get("tip") == stall["tip"])
        else:   # replaced by a next step that waited: the archive holds no put of it
            build = again = r.get("action") == "replaced" and r.get("next_id") not in puts
        reput = reput or (build and r["at"] < until)
        if again and same < r["at"] < until:
            return "landed_after_reput"
    if reput:
        return "retried_and_landed"
    # an archive that starts after the stall may have missed its re-put: silence there proves nothing
    return "landed_without_reput" if min(r["at"] for r in moves if r.get("at")) <= stall["t"] else "unlabelled"


def format_stall(s):
    c = s["classifier"]
    if c is None:
        said = "no prediction"
    else:
        p = " p=%.2f" % c["p"] if isinstance(c.get("p"), (int, float)) else ""
        said = "%s%s (%s %s)" % (c.get("label") or "?", p, c.get("provider") or "?", c.get("model") or "?")
    if c is not None and not s["shadow"]:
        said += " not scored: no shadow raise"
    return "%s  %s  %s  %s  %s  %s" % (time.strftime("%Y-%m-%d %H:%MZ", time.gmtime(s["t"])), s["host"] or "?",
                                       s["repo"] or "?", s["branch"] or s["topic"] or "?", said, s["outcome"])


def count_labels(raised):
    """How many of RAISED have each outcome, and what they say a retry would have done, `landed_after_reput` counted
    both ways (R16): as a retry, and left out."""
    n = collections.Counter(s["outcome"] for s in raised)
    retry, not_retry, unsure = n["retried_and_landed"], n["reworked"] + n["dropped"] + n["landed_without_reput"], n["landed_after_reput"]
    return {"outcomes": {o: n[o] for o in OUTCOMES},
            "reput_as_retry": {"retry": retry + unsure, "raise": not_retry},
            "reput_left_out": {"retry": retry, "raise": not_retry}}


def auroc(pairs):
    """Probability that a retry ranks above a raise; ties count half, a missing class is undefined."""
    pos, neg = [p for p, y in pairs if y], [p for p, y in pairs if not y]
    if not pos or not neg:
        return None
    return sum(1.0 if p > n else 0.5 if p == n else 0.0 for p in pos for n in neg) / (len(pos) * len(neg))


def ece(pairs, bins=10):
    """Expected calibration error in equal-width probability bins, including p=1 in the last."""
    if not pairs:
        return None
    out = 0.0
    for b in range(bins):
        group = [(p, y) for p, y in pairs if b / bins <= p < (b + 1) / bins or (b == bins - 1 and p == 1)]
        if group:
            out += abs(sum(p - y for p, y in group)) / len(pairs)
    return out


def boot(vals, n=1000, seed=20261215):
    """Deterministic percentile bootstrap interval for the mean (stalls resampled with replacement)."""
    if not vals:
        return None, None
    rnd = random.Random(seed)
    means = sorted(sum(rnd.choice(vals) for _ in vals) / len(vals) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n)]


def _metrics(preds, golds):
    n = len(golds)
    hits = [int(p == g) for p, g in zip(preds, golds)]
    tp = sum(p == g == 1 for p, g in zip(preds, golds))
    fp = sum(p == 1 and g == 0 for p, g in zip(preds, golds))
    fn = sum(p == 0 and g == 1 for p, g in zip(preds, golds))
    tn = sum(p == g == 0 for p, g in zip(preds, golds))
    return {"n": n, "accuracy": sum(hits) / n if n else None, "ci95": list(boot(hits)),
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "false_retry_rate": fp / (fp + tn) if fp + tn else None}


def _jev_prediction(c):
    """Only complete Jev answers count toward the bar; p is the probability of retry, not label confidence."""
    p = c.get("p") if isinstance(c, dict) else None
    return (isinstance(c, dict) and c.get("provider") == "jev" and c.get("label") in ("retry", "raise")
            and isinstance(c.get("model"), str) and bool(c["model"].strip())
            and type(p) in (int, float) and 0 <= p <= 1)


def evaluate(raised, min_labelled=MIN_LABELLED):
    """Score already-labelled stalls twice (R16). Each reading meets the bar on its own eligible rows."""
    labels = count_labels(raised)
    result = dict({"raised": len(raised), "predicted": sum(s["classifier"] is not None for s in raised),
                   "min_labelled": max(1, min_labelled), "stalls": raised}, **labels, readings={})
    for key in ("reput_as_retry", "reput_left_out"):
        rows = [s for s in raised if s["shadow"] and s["outcome"] != "unlabelled" and _jev_prediction(s["classifier"])
                and (key == "reput_as_retry" or s["outcome"] != "landed_after_reput")]
        reading = {"jev_labelled": len(rows), "ready": len(rows) >= result["min_labelled"]}
        result["readings"][key] = reading
        if not reading["ready"]:
            continue
        golds = [int(s["outcome"] in ("retried_and_landed", "landed_after_reput")) for s in rows]
        pairs = [(s["classifier"]["p"], g) for s, g in zip(rows, golds)]
        jev = _metrics([int(s["classifier"]["label"] == "retry") for s in rows], golds)
        base = _metrics([0] * len(rows), golds)
        # per stall, Jev's hit less the baseline's: +1 a right retry, -1 a false one
        diff = [(2 * g - 1) * (s["classifier"]["label"] == "retry") for s, g in zip(rows, golds)]
        reading.update(baseline_raise_all=base, jev_logged=jev, delta_accuracy=jev["accuracy"] - base["accuracy"],
                       delta_ci95=list(boot(diff)), models=dict(collections.Counter(s["classifier"]["model"] for s in rows)),
                       auroc=auroc(pairs), ece=ece(pairs),
                       thresholds={str(th): _metrics([int(p >= th) for p, _ in pairs], golds) for th in THRESHOLDS})
    result["ready"] = all(r["ready"] for r in result["readings"].values())
    return result


def _fmt(v, scale=100, suffix="%"):
    return "—" if v is None else "%.3f%s" % (scale * v, suffix)


def _metric_row(name, m, auc=None, calibration=None):
    return "| %s | %d | %s (%s–%s) | %s | %s | %s | %s | %s |" % (
        name, m["n"], _fmt(m["accuracy"]), _fmt(m["ci95"][0]), _fmt(m["ci95"][1]),
        _fmt(m["precision"]), _fmt(m["recall"]), _fmt(m["false_retry_rate"]), _fmt(auc, 1, ""), _fmt(calibration, 1, ""))


def format_report(res):
    lines = ["Raised unsure stalls: %d (%d with a prediction)" % (res["raised"], res["predicted"]),
             "What happened next: " + ", ".join("%s %d" % kv for kv in res["outcomes"].items())]
    for key, how in (("reput_as_retry", "as a retry"), ("reput_left_out", "left out")):
        lines.append("  landed_after_reput %s: %d to retry, %d to raise" % (how, res[key]["retry"], res[key]["raise"]))
    lines.extend(format_stall(s) for s in res["stalls"])
    for key, r in res["readings"].items():
        lines += ["", "landed_after_reput %s: %d labelled Jev predictions of %d needed" % (
            "as a retry" if key == "reput_as_retry" else "left out", r["jev_labelled"], res["min_labelled"])]
        if not r["ready"]:
            lines.append("Not enough labelled stalls yet — plan.stall stays in shadow.")
            continue
        lines += ["", "| arm | n | accuracy (95% CI) | precision (retry) | recall (retry) | false-retry rate | AUROC | ECE |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- |",
                  _metric_row("raise everything (baseline)", r["baseline_raise_all"]),
                  _metric_row("Jev (logged label)", r["jev_logged"], r["auroc"], r["ece"])]
        lines.extend(_metric_row("Jev (p >= %s)" % th, m) for th, m in r["thresholds"].items())
        lines.append("Delta vs raise everything: %+.1f pp (paired 95%% CI %+.1f to %+.1f)." % (
            100 * r["delta_accuracy"], 100 * r["delta_ci95"][0], 100 * r["delta_ci95"][1]))
        lines.append("Models: " + ", ".join("%s %d" % kv for kv in sorted(r["models"].items())))
    lines += ["", "Arming stays the owner's: at 30 labels in both readings, record these numbers and a new arming D-item in "
              "docs/jev-usage-2026-12-14.md before switching CLASSIFY_SHADOW off. S10's key sync remains a prerequisite."]
    return "\n".join(lines)


def _read_all(paths):
    """Every record of PATHS, or None once one that cannot be read is said."""
    rows = []
    for p in paths:
        try:
            rows.extend(_read_records(p))
        except (OSError, ValueError) as e:
            print("stalls bench: cannot read %s: %s" % (p, getattr(e, "strerror", None) or e), file=sys.stderr)
            return None
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--stalls", nargs="+", metavar="FILE",
                    help="stalls.jsonl file(s), one or more hosts' (default: STALLS_LOG, else the tick's own log)")
    ap.add_argument("--moves", nargs="+", metavar="FILE",
                    help="archive(s) of the queue's put and depart moves (default: STALLS_ARCHIVE, else health's own)")
    ap.add_argument("--json", action="store_true", help="print one JSON object")
    ap.add_argument("--min-labelled", type=int, default=MIN_LABELLED,
                    help="minimum labelled Jev predictions per reading (default: 30; override for offline exploration)")
    a = ap.parse_args(argv)
    if a.min_labelled < 1:
        ap.error("--min-labelled must be positive")
    lines = _read_all(a.stalls or [_default_stalls()])
    if lines is None:
        return 2
    archive = a.moves or [_default_moves()]
    if not a.moves and not os.path.lexists(archive[0]):
        print("stalls bench: no archive at %s yet: no stall is labelled from the queue" % archive[0], file=sys.stderr)
        archive = []
    moves = _read_all(archive)
    if moves is None:
        return 2
    raised = extract_raised(lines)
    for s in raised:
        s["outcome"] = label_stall(s, lines, moves)
    result = evaluate(raised, a.min_labelled)
    if a.json:
        print(json.dumps(result, indent=2))
    else:
        print(format_report(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
