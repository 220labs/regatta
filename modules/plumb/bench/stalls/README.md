# bench/stalls — does `plan.stall` beat raising everything?

While `CLASSIFY_SHADOW` is true, helm asks its classifier about unsure stalls, records `label`, `p`, `provider` and
`model` on their raise lines, raises every stall and retries none. This bench reads those lines and what happened
next. It sends no model requests, collects no live queue data, writes no archive and changes no switch.

S10 of the Jev gates split remains the live prerequisite: the owner syncs the local key in a terminal on each Mac,
then checks it. The gate table's `plan.stall` row must also name provider `jev`: the shipped row names Claude, whose
answers never count. Until that is done, failed calls supply no predictions. A stall never answered does not count. One
still raised when the key starts working is answered then, and counts from its first shadow raise. Shadow stays on until the owner decides to arm it after reading the scores.

```bash
python3 modules/plumb/bench/stalls/score.py
python3 modules/plumb/bench/stalls/score.py --stalls FILE ... --moves FILE ... --json
```

The default stall log is `STALLS_LOG`, else `Library/Logs/claude-weekly/stalls.jsonl` under the user's home, matching
helm's tick. The default archive is `STALLS_ARCHIVE`, else `bench/stalls/moves.jsonl` in the core's log directory.
Use `--stalls` and `--moves` to combine files from several hosts; repeated raise lines count once per stall/run.
A missing default archive is reported on stderr and labels nothing from the queue (exit 0). An explicitly requested file that
cannot be read or parsed exits 2. JSON Lines and JSON arrays are supported; torn JSON Lines records are skipped.

Lighthouse's daily health pass keeps the queue's `put` and `depart` moves, deduplicated by `uid`, before the queue's
14-day moves window expires. The bench never uses the 500-row removal log. A departure needs a `proof` and its
entry's archived `put` naming the repo; a departure with no such put labels nothing. A waiting next step can enter
as `held` instead of `put`, so its later departure supplies no label. A repo leaf shared by two repos on the same
branch also supplies no label. Outcomes arrive about seven days after landing or cancellation, when the queue
records the departure; the original 54-day estimate for 30 predictions is nearer 61 days, and can be longer.

The existing label rules join subsequent stalls and archived moves on repo and branch:

- `retried_and_landed`: landed after a build was put again on a brief proved the same; gold is retry (1).
- `landed_without_reput`: landed with no build put seen since, its own finish apart; gold is raise (0), as the work reads
  as done. A session resumed by hand, a build the queue ran again in place (its entry keeps its id, and the archive keeps
  no row of it) and a re-put lost in a hole inside the archive leave the same rows and are counted here. A stall older
  than the archive's first row is `unlabelled` instead.
- `reworked`: a later stall on a changed brief before departure, or with no end yet; gold is raise (0).
- `dropped`: cancelled with `action: removed`; gold is raise (0). Most cancellations are replacements and do not count.
- `landed_after_reput`: landed after a build was put again without proof of an unchanged brief. A matching put's tip
  or a later stall on the same brief proves sameness, the later stall even with no put seen. A moved branch alone does not prove a changed brief.
- `unlabelled`: no provable outcome; excluded from scores.

Only a stall the shadow itself raised is scored (its `why` says so), timed from that raise. A stall a rule raised, or one
raised because the call failed, may carry an answer too; an armed tick would have raised it all the same, so it is listed
as not scored.

The report scores `landed_after_reput` twice: as retry, and left out. **Each reading independently needs 30 labelled
Jev predictions.** A prediction must name provider `jev`, a model, label `retry` or `raise`, and a numeric probability
in [0, 1]. Failed calls, other providers and malformed answers remain visible but never meet the bar. `p` means
probability of retry, including when the logged label is raise. `--min-labelled N` overrides the bar only for
offline exploration; it does not authorize arming. JSON's `readings` holds each sample size and readiness;
top-level `ready` requires both readings. `stalls` retains the per-stall evidence and labels.

For each ready reading, Jev's logged labels and the raise-everything baseline use exactly the same stalls. The
report gives accuracy with a deterministic 1,000-resample percentile bootstrap 95% interval, retry precision and
recall, false-retry rate (false retries / gold raises), AUROC (ties count half), ten-bin ECE and thresholds 0.5,
0.6, 0.7, 0.8 and 0.9 (`p >= threshold`). Undefined denominators or single-class AUROC print as a dash (JSON null).
Accuracy delta is Jev minus the baseline, in percentage points, with a bootstrap interval over the same stalls' paired
differences. `models` counts the answers by version: read a mixed sample with care. The intervals resample stalls independently;
correlated stalls and uncertain labels limit what they establish. Thresholds are exploratory, not an automatic
choice. `reworked` needs no departure, so the newest week can add raises before its retries are labelled, and a fix round
on a changed brief that stalls later reads as rework even after a good retry. No report declares an arming win: after both readings reach 30, record their scores and the margin over
raising everything in a new owner arming D-item before changing shadow mode.
