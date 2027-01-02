"""ops_s13 — overdraw reset closers, outage recurrence, close hints and digest (issue loop S13).

Loaded by lighthouse's bin/ops through OPS (like ops_land). Overdraw closers run in `ops sample`
using fresh account-limit / drain proof; recurrence runs under recur.lock in `ops ingest` using the
shared class table (issue_classes) and the quiet issue writer (helm's ask, gated on ops arm).
"""
import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any

import issue_classes

OVERDRAW_RE = re.compile(r"^(?:Overdraw: (\S+) past its week bar|Lend lift: (\S+) lent past its lend bar), "
                         r"the week to (\d{4}-\d{2}-\d{2}|unknown)$")   # account's two titles (a loan: account-drain S4)
WEEK_S = 7 * 86400
KEEP_S = 30 * 86400
SAID_AGAIN = "Reopened/occurred again ("   # opens the comment on a bug whose key opened again; ops_bound reads it


def recur_state_file(o: Any) -> Path:
    return o.common.LOG_DIR / "ops-recur.json"


def recur_pending_file(o: Any) -> Path:
    return o.common.LOG_DIR / "ops-recur-pending.jsonl"


def recur_log_file(o: Any) -> Path:
    return o.common.LOG_DIR / "ops-recur.jsonl"


def _write_json(path: Path, data: Any) -> None:
    os.makedirs(path.parent, exist_ok=True)
    tmp = path.with_name(path.name + ".%d.tmp" % os.getpid())
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _append_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    os.makedirs(path.parent, exist_ok=True)
    text = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.write(fd, text.encode("utf-8"))
    finally:
        os.close(fd)


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    try:
        raw = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for ln in raw:
        try:
            obj = json.loads(ln)
        except ValueError:
            obj = None
        if isinstance(obj, dict):
            out.append(obj)
    return out


def _drain_week_resets(o: Any) -> dict[str, list[dict[str, Any]]]:
    """Map {account: [row, ...]} of scheduled week resets recorded in drain.jsonl."""
    out: dict[str, list[dict[str, Any]]] = {}
    for r in _read_jsonl(o.common.LOG_DIR / "drain.jsonl"):
        if (r.get("kind") == "reset" and r.get("window") == "week"
                and r.get("cause") == "scheduled" and isinstance(r.get("account"), str) and o.num(r.get("reset_at"))):
            out.setdefault(r["account"], []).append(r)
    return out


def _overdraw_proof(o: Any, label: str, wk_end: str, created_ts: Any, weeks: Any, drain_resets: dict[str, list[dict[str, Any]]]) -> Any:
    """Return fresh sensor epoch proving `wk_end` has reset for `label`, or None."""
    w = (weeks or {}).get(label) if isinstance(weeks, dict) else None
    w = w if isinstance(w, dict) else {}
    sampled = w.get("sampled") if o.num(w.get("sampled")) else None
    if not sampled:
        return None
    if wk_end != "unknown":
        day_start = o.epoch(wk_end + "T00:00:00Z")
        day_end = o.epoch(wk_end + "T23:59:59Z")
        if day_start is None or day_end is None:
            return None
        wr = w.get("weekly_resets") if o.num(w.get("weekly_resets")) else None
        if wr and wr > day_end + 86400 and sampled > day_start and (not created_ts or sampled >= created_ts):
            return sampled
        candidates = [r["reset_at"] for r in drain_resets.get(label, ()) if day_start - 43200 <= r["reset_at"] <= day_end + 43200]
        rolled = ((w.get("rolled") or {}).get("week") or {}).get("resets") if isinstance(w.get("rolled"), dict) else None
        if o.num(rolled) and day_start - 43200 <= rolled <= day_end + 43200:
            candidates.append(rolled)
        if any(sampled > rt for rt in candidates) and w.get("weekly") is not None:
            return sampled
        return None
    if not created_ts:
        return None
    candidates = [r["reset_at"] for r in drain_resets.get(label, ()) if r["reset_at"] > created_ts]
    rolled = ((w.get("rolled") or {}).get("week") or {}).get("resets") if isinstance(w.get("rolled"), dict) else None
    if o.num(rolled) and rolled > created_ts:
        candidates.append(rolled)
    if any(sampled > rt for rt in candidates) and w.get("weekly") is not None:
        return sampled
    return None


def _open_overdraws(ask: Any, repo: str) -> tuple[Any, Any]:
    """Fetch open issues labelled `overdraw` from REPO, or (None, why)."""
    out = []
    for page in range(1, 6):
        _, data, why = ask.gh_api("GET", "/repos/%s/issues?state=open&per_page=100&labels=overdraw&page=%d" % (repo, page))
        if why or not isinstance(data, list):
            return None, why or "open overdraw lookup returned no list"
        out.extend(i for i in data if isinstance(i, dict) and "pull_request" not in i)
        if len(data) < 100:
            return out, None
    return out, None


def overdraw_closers(o: Any, weeks: Any, now: float) -> list[str]:
    """Close open overdraw issues once fresh account-limits/drain readings prove their week reset."""
    drain_resets = _drain_week_resets(o)
    has_sensor = bool(drain_resets) or any(
        isinstance(v, dict) and (o.num(v.get("weekly_resets")) or v.get("rolled"))
        for v in (weeks or {}).values()
    )
    if not has_sensor:
        return []
    ask, _ = o.helm_ask()
    if not ask:
        return []
    repo, _ = ask.logbook()
    if not repo:
        return []
    issues, err = _open_overdraws(ask, repo)
    if err:
        return ["overdraw: open issues unread (%s)" % err]
    lines = []
    for it in issues:
        m = OVERDRAW_RE.match(str(it.get("title") or ""))
        num_id = it.get("number")
        if not m or not isinstance(num_id, int):
            continue
        over, lent, wk_end = m.groups()
        label = over or lent
        proof_ts = _overdraw_proof(o, label, wk_end, o.epoch(it.get("created_at")), weeks, drain_resets)
        if not proof_ts:
            continue
        ok, cerr = ask.issue_state(
            num_id, "closed",
            "Cleared: %s's week to %s reset (fresh sensor reading at %s)." % (label, wk_end, o.iso(proof_ts)),
        )
        lines.append("overdraw %s: issue #%d %s" % (
            label, num_id, "closed on week reset" if ok else "left open (%s); the next sample tries again" % cerr))
    return lines


def update_open_hints(opened: dict[str, Any], by_issue: dict[str, list[dict[str, Any]]]) -> None:
    """Cache recovery/disposition close hints on open issues when their closing comment arrives in an earlier pass."""
    for n, comments in by_issue.items():
        if n in opened:
            hint = issue_classes.hint_from_comments(opened[n].get("class_id"), comments)
            if hint:
                opened[n]["close_hint"] = hint


def recur_lock(o: Any) -> Any:
    """Exclusive non-blocking flock over ops-recur state, or None when held."""
    path = o.common.LOG_DIR / "recur.lock"
    os.makedirs(path.parent, exist_ok=True)
    fh = open(path, "a", encoding="utf-8")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return None
    return fh


def _recur_body(cls_id: str, census_class: str, subj: str, openings: list[dict[str, Any]]) -> str:
    """Build quiet recurring bug body (no @mentions, no fenced secrets)."""
    lines = [
        "Recurring %s outage: `%s` opened %d times within 7 days." % (cls_id, subj, len(openings)),
        "",
        "- class: %s" % census_class,
        "- key: `%s`" % subj,
        "- episodes in window:",
    ]
    for x in openings[-5:]:
        ref = x.get("url") or ("#%s" % x.get("number"))
        ts_str = datetime.datetime.fromtimestamp(x["ts"], datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        lines.append("  - %s (%s at %s)" % (ref, x.get("event") or "opened", ts_str))
    return "\n".join(lines)


def _bug_still_open(ask: Any, repo: str, number: int) -> tuple[Any, Any]:
    """Return ('open', None) | ('closed', closed_iso_or_none) | (None, None) if unreadable. A bug deleted or moved
    away (404, 410) reads closed: left unread, it would hold its key's comments forever."""
    status, data, why = ask.gh_api("GET", "/repos/%s/issues/%d" % (repo, int(number)))
    # helm's ask road reports a gh failure as status 0 and the error in `why` (common.py reads both roads alike)
    if status in (404, 410) or re.search(r"HTTP 404|HTTP 410|Not Found|\bGone\b", str(why or "")):
        return "closed", None
    if why or not isinstance(data, dict) or data.get("state") not in ("open", "closed"):
        return None, None
    return data.get("state"), data.get("closed_at")


def _retire_bug(o: Any, ent: dict[str, Any], closed_ts: int) -> None:
    """Move `ent['bug']` to `closed_bugs` and rebuild remaining queue items past `closed_ts`."""
    bug = ent.pop("bug", None)
    if isinstance(bug, dict):
        ent.setdefault("closed_bugs", []).append(dict(bug, closed_at=closed_ts))
    old_q = ent.get("queue") or []
    if not old_q:
        return
    cls_id = ent.get("class_id") or "?"
    census_class = next((q.get("census_class") for q in old_q if q.get("census_class")), cls_id)
    subj = next((q.get("subj") for q in old_q if q.get("subj")), "")
    dest = next((q.get("dest") for q in old_q if q.get("dest")), None)
    new_q: list[dict[str, Any]] = []
    after = max((b.get("closed_at") or 0 for b in ent.get("closed_bugs") or ()), default=0)
    for q in sorted((x for x in old_q if int(x.get("ts") or 0) > after), key=lambda x: int(x.get("ts") or 0)):
        qts = int(q["ts"])
        recent = [x for x in ent.get("openings") or () if qts - WEEK_S < x["ts"] <= qts and x["ts"] > after]
        if any(nq.get("kind") == "file" for nq in new_q):
            new_q.append(dict(q, kind="comment"))
        elif len(recent) >= 3:
            new_q.append({"kind": "file", "dest": q.get("dest") or dest, "number": q.get("number"),
                          "event": q.get("event"), "ts": qts, "subj": (q.get("subj") or subj)[:120],
                          "census_class": q.get("census_class") or census_class,
                          "count": len(recent), "body": _recur_body(cls_id, census_class, q.get("subj") or subj, recent)})
    old_q[:] = new_q
    ent["queue"] = old_q


def _flush_item(o: Any, ent: dict[str, Any], sha: str, item: dict[str, Any], ask: Any, now: float, events: list[dict[str, Any]]) -> tuple[bool, Any]:
    """Execute one queued file/comment action; return (done_bool, line_str_or_None)."""
    cls_name = ent.get("class_id") or "?"
    bug = ent.get("bug") if isinstance(ent.get("bug"), dict) else None
    if bug:
        state, closed_iso = _bug_still_open(ask, bug["repo"], bug["number"])
        if state is None:
            return False, "ops recur: #%d state unread; retry next pass" % bug["number"]
        if state == "closed":
            closed_ts = (o.epoch(closed_iso) if closed_iso else None) or int(now)
            _retire_bug(o, ent, closed_ts)
            return False, None
        ep_num = item.get("number")
        ep_tag = ep_num if ep_num is not None else 0
        ts_str = datetime.datetime.fromtimestamp(item["ts"], datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        note = SAID_AGAIN + "%s #%s at %s)." % (item.get("event") or "opened", ep_num, ts_str)
        op_id = "recur-c-%s-%s-%d" % (sha[:10], ep_tag, int(item["ts"]))
        cid, err = ask.issue_comment(bug["repo"], bug["number"], note, op=op_id)
        if not cid:
            return False, "ops recur: comment on #%d failed (%s)" % (bug["number"], err)
        events.append({"ts": int(now), "event": "commented", "class_id": cls_name, "key_sha": sha, "bug": bug["number"]})
        return True, "ops recur: commented on #%d (%s)" % (bug["number"], cls_name)
    if item.get("kind") != "file":
        return True, None
    seq = len(ent.get("closed_bugs") or ()) + 1
    title = ("Recurring %s: %s" % (cls_name, item.get("subj") or sha))[:200]
    dest = item.get("dest")
    op = "recur-%s-%d" % (sha[:16], seq)
    # issue_open looks its op up only after a lost reply; a try kept for a later pass looks first (its docstring),
    # or an earlier POST that reached GitHub with its reply and lookup both lost files a second bug
    since = datetime.datetime.fromtimestamp(int(item["ts"]), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    n, err = ask.issue_by_op(dest, op, since=since)
    if not n and err:
        return False, "ops recur: bug lookup before filing inconclusive (%s); retry next pass" % err
    if not n:
        n, err = ask.issue_open(title, item.get("body") or "", labels=("bug", "recurring"),
                                mention=False, repo=dest, op=op, since=since)
    if not n:
        return False, "ops recur: bug open failed (%s)" % err
    ent["bug"] = {"repo": dest, "number": n, "opened_at": int(item["ts"])}
    events.append({"ts": int(now), "event": "filed", "class_id": cls_name, "key_sha": sha, "bug": n, "count": item.get("count")})
    return True, "ops recur: filed recurring bug #%d (%s)" % (n, cls_name)


def _load_recur_state(path: Path) -> dict[str, Any]:
    try:
        st = json.loads(path.read_text(encoding="utf-8"))
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError, UnicodeDecodeError):
        return {}


def _run_recur_locked(o: Any, openings: Any, now: float) -> list[str]:
    table = issue_classes.load_table()
    path = recur_state_file(o)
    st = _load_recur_state(path)
    keys = st.setdefault("keys", {})
    logbook = (o.common.config_lines("helm/logbook-repo") or [None])[0]
    arm, _ = o.armed()
    ask, awhy = o.helm_ask() if arm else (None, "not armed")
    events: list[dict[str, Any]] = []
    lines: list[str] = []
    dirty = False
    ordered = sorted(openings or (), key=lambda x: (int(x.get("ts") or now), int((x.get("issue") or {}).get("number") or 0)))
    if arm and ask:
        for op in ordered:
            iss = op.get("issue") or {}
            if not issue_classes.recur_eligible(iss.get("title"), iss.get("labels"), table):
                continue
            _, _, sha = issue_classes.recur_key(iss.get("title"), table)
            ent = keys.get(sha)
            bug = ent.get("bug") if isinstance(ent, dict) and isinstance(ent.get("bug"), dict) else None
            if bug:
                state, closed_iso = _bug_still_open(ask, bug["repo"], bug["number"])
                if state == "closed":
                    _retire_bug(o, ent, (o.epoch(closed_iso) if closed_iso else None) or int(now))
                    dirty = True
    for op in ordered:
        iss = op.get("issue") or {}
        if not issue_classes.recur_eligible(iss.get("title"), iss.get("labels"), table):
            continue
        cls, subj, sha = issue_classes.recur_key(iss.get("title"), table)
        ts = int(op.get("ts") or now)
        ent = keys.setdefault(sha, {"class_id": cls["id"], "openings": []})
        seen = {(x.get("slug"), x.get("number"), x.get("event"), x.get("ts")) for x in ent["openings"]}
        sig = (op.get("slug"), iss.get("number"), op.get("event"), ts)
        if sig in seen:
            continue
        dirty = True
        ent["openings"].append({"slug": op.get("slug"), "number": iss.get("number"), "ts": ts,
                                "event": op.get("event"), "url": iss.get("html_url")})
        ent["openings"] = sorted((x for x in ent["openings"] if now - x["ts"] <= KEEP_S), key=lambda x: x["ts"])
        after = max((b.get("closed_at") or 0 for b in ent.get("closed_bugs") or ()), default=0)
        recent = [x for x in ent["openings"] if ts - WEEK_S < x["ts"] <= ts and x["ts"] > after]
        queue = ent.setdefault("queue", [])
        item = None
        if ent.get("bug") or any(q.get("kind") == "file" for q in queue):
            item = {"kind": "comment", "dest": logbook or op.get("slug"), "number": iss.get("number"),
                    "event": op.get("event"), "ts": ts, "subj": subj[:120], "census_class": cls["census_class"]}
        elif len(recent) >= 3:
            item = {"kind": "file", "dest": logbook or op.get("slug"), "number": iss.get("number"),
                    "event": op.get("event"), "ts": ts, "subj": subj[:120], "census_class": cls["census_class"],
                    "count": len(recent), "body": _recur_body(cls["id"], cls["census_class"], subj, recent)}
        if item is None:
            continue
        if arm:
            queue.append(item)
            continue
        # unarmed: the would event alone, never a queue — kept, the first armed pass would post a stale episode's
        # bug and one comment per opening since; the first armed opening judges its own week instead
        events.append({"ts": int(now), "event": "would", "would": item["kind"], "class_id": ent.get("class_id"), "key_sha": sha})
        lines.append("ops recur: would %s for %s (%s)" % (item["kind"], ent.get("class_id"), awhy or "not armed"))
    for sha, ent in sorted(keys.items()):
        queue = ent.get("queue") or []
        if not queue:
            continue
        if not arm or not ask:
            first = queue[0]
            if not arm:
                # a queue an armed pass left (a refused filing) is dropped once the desk is off, as an unarmed
                # pass never queues: re-arming weeks later would otherwise post that stale episode's bug
                ent["queue"] = []
                dirty = True
            tag = "would:%s:%s" % (first.get("kind"), first.get("number"))
            if ent.get("last_would") != tag:
                ent["last_would"] = tag
                dirty = True
                events.append({"ts": int(now), "event": "would", "would": first.get("kind"),
                               "class_id": ent.get("class_id"), "key_sha": sha})
                lines.append("ops recur: would %s for %s (%s)" % (first.get("kind"), ent.get("class_id"), awhy or "not armed"))
            continue
        while queue:
            dirty = True
            had = bool(ent.get("bug"))
            ok, ln = _flush_item(o, ent, sha, queue[0], ask, now, events)
            if ln:
                lines.append(ln)
            if ok:
                queue.pop(0)
            elif had and not ent.get("bug") and ent.get("queue"):
                queue = ent["queue"]
                continue  # _flush_item retired a closed bug and rebuilt `queue` — process rebuilt head now
            else:
                break
        if not queue:
            ent.pop("queue", None)
    if events or dirty:
        _write_json(path, st)
        _append_rows(recur_log_file(o), events)
    return lines


def _slim_opening(op: dict[str, Any]) -> dict[str, Any]:
    iss = op.get("issue") or {}
    return {"repo": op.get("repo"), "slug": op.get("slug"), "event": op.get("event"), "ts": op.get("ts"),
            "issue": {k: iss.get(k) for k in ("number", "title", "labels", "html_url")}}


def _locked_append(path: Path, data: str) -> None:
    """Append under an flock on the file itself; reopen when a drain renamed it away between open and lock."""
    os.makedirs(path.parent, exist_ok=True)
    while True:
        fh = open(path, "a", encoding="utf-8")
        try:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                same = os.fstat(fh.fileno()).st_ino == os.stat(path).st_ino
            except FileNotFoundError:
                same = False
            if same:
                fh.write(data)
                fh.flush()
                return
        finally:
            fh.close()


def append_pending(o: Any, openings: Any) -> None:
    """Keep a pass's openings on disk before the intake cursor moves past them (ops ingest, under intake.lock):
    in memory alone, a recurrence pass skipped on recur.lock, or a crash in classify or land, loses them."""
    rows = [_slim_opening(op) for op in openings or () if isinstance(op, dict)]
    if rows:
        _locked_append(recur_pending_file(o), "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))


def _take_pending(o: Any) -> list[Path]:
    """Rename the pending file to a take file (under its flock), and list every take file a crashed pass left."""
    path = recur_pending_file(o)
    if path.exists():
        with open(path, "a", encoding="utf-8") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            if path.exists():
                os.replace(path, path.with_name("%s.take-%d" % (path.name, time.time_ns())))
    return sorted(path.parent.glob(path.name + ".take-*"))


def run_recur(o: Any, openings: Any = None, now: Any = None) -> list[str]:
    """Track eligible outage openings under recur.lock and file/comment quiet recurring bugs. Drains the pending
    file `ops ingest` wrote; a take file is removed only after the state that holds its openings is written."""
    now = time.time() if now is None else now
    lock = recur_lock(o)
    if lock is None:
        return ["ops recur: another pass holds %s; its openings wait in %s" % (
            o.common.LOG_DIR / "recur.lock", recur_pending_file(o).name)]
    try:
        takes = _take_pending(o)
        all_openings = list(openings or ())
        read, unread = [], []
        for tf in takes:
            try:
                tf.stat()
                with tf.open(encoding="utf-8"):
                    pass
            except OSError:
                # left for the next pass: a take file goes only once the state holding its openings is written
                unread.append(tf)
                continue
            all_openings.extend(_read_jsonl(tf))
            read.append(tf)
        lines = _run_recur_locked(o, all_openings, float(now))
        for tf in read:
            tf.unlink(missing_ok=True)
        lines += ["ops recur: %s unreadable, kept for the next pass" % tf.name for tf in unread]
        return lines
    finally:
        lock.close()


def digest_s13(o: Any, since: float) -> tuple[dict[str, Any], dict[str, int]]:
    """Aggregate recovery vs disposition outcomes from intake.jsonl and recurrence counts from ops-recur.jsonl."""
    outcomes: dict[str, Any] = {"recovery": 0, "disposition": 0, "by_class": {}}
    for r in o.ops_scopes.open_rows(o, _read_jsonl(o.intake_file())):
        if r.get("event") == "closed" and o.num(r.get("seen")) and r["seen"] >= since and r.get("outcome") in ("recovery", "disposition"):
            out = r["outcome"]
            outcomes[out] += 1
            cid = str(r.get("issue_class") or r.get("kind") or "other")
            c = outcomes["by_class"].setdefault(cid, {"recovery": 0, "disposition": 0})
            c[out] += 1
    recur = {"filed": 0, "commented": 0, "would": 0}
    for r in _read_jsonl(recur_log_file(o)):
        if o.num(r.get("ts")) and r["ts"] >= since and r.get("event") in recur:
            recur[r["event"]] += 1
    return outcomes, recur


def digest(o: Any, days: float, now: Any = None) -> dict[str, Any]:
    """The logged week's counts: verdicts, land outcomes, recovery vs disposition closes, and recurrence."""
    now = time.time() if now is None else now
    every = o.ops_scopes.open_rows(o, o.read_verdicts(now - days * 86400))
    rows = [r for r in every if "amends" not in r and r.get("event") != "bound"]
    d: dict[str, Any] = {
        "days": days, "verdicts": len(rows), "issues": len({r.get("key") for r in rows}),
        "by_rung": {}, "by_kind": {}, "by_would": {}, "refused": {},
        "rung1_published": {"yes": 0, "no": 0, "unknown": 0}, "errors": 0,
        "gate_usd": round(sum(float(r.get("gate_cost_usd") or 0) for r in rows), 4),
        "run_usd": round(sum(float(r.get("run_cost_usd") or 0) for r in every), 4),
        "takeable": sum(1 for r in rows if r.get("takeable")), "labelled": sum(1 for r in rows if r.get("laid")),
        "land": {},
    }
    for e in _read_jsonl(o.land_log_file()):
        if o.num(e.get("ts")) and e["ts"] >= now - days * 86400 and isinstance(e.get("event"), str) and not e.get("error"):
            d["land"][e["event"]] = d["land"].get(e["event"], 0) + 1
    for r in rows:
        if r.get("error"):
            d["errors"] += 1
            continue
        for k, v in (("by_rung", str(r.get("rung"))), ("by_kind", str(r.get("kind"))), ("by_would", str(r.get("would")))):
            d[k][v] = d[k].get(v, 0) + 1
        for c, v in (r.get("caps") or {}).items():
            if v != "ok":
                d["refused"][c] = d["refused"].get(c, 0) + 1
        if r.get("rung") == 1:
            p = r.get("published") if r.get("published") in ("yes", "no") else "unknown"
            d["rung1_published"][p] += 1
    ratio, _ = o.common.cost_ratio()
    d["gate_effective_usd"] = round(d["gate_usd"] * ratio, 4) if ratio else None
    d["run_effective_usd"] = round(d["run_usd"] * ratio, 4) if ratio else None
    outcomes, recur = digest_s13(o, now - days * 86400)
    d["outcomes"], d["recur"] = outcomes, recur
    d["bound"] = o.ops_bound.digest(o, every, now - days * 86400)
    return d


def cmd_digest(o: Any, a: Any) -> int:
    """CLI handler for `ops digest`."""
    try:
        d = digest(o, a.days)
    except o.Refused as e:
        print("ops digest: %s" % e, file=sys.stderr)
        return 3
    if a.json:
        print(json.dumps(d, indent=1, sort_keys=True))
        return 0
    names = {"0": "none", "1": "just happens", "2": "a skipper's ship", "3": "ask", "4": "alarm"}
    print("ops digest: the last %d days — %d verdicts on %d issues, %d errors" % (d["days"], d["verdicts"], d["issues"], d["errors"]))
    for k in sorted(d["by_rung"]):
        print("  rung %s (%s): %d" % (k, names.get(k, k), d["by_rung"][k]))
    print("  would:   %s" % (", ".join("%s %d" % kv for kv in sorted(d["by_would"].items())) or "none"))
    print("  kinds:   %s" % (", ".join("%s %d" % kv for kv in sorted(d["by_kind"].items())) or "none"))
    print("  refused: %s" % (", ".join("%s %d" % kv for kv in sorted(d["refused"].items())) or "none"))
    p = d["rung1_published"]
    print("  rung 1 on published paths (D4's fact): %d yes, %d no, %d unknown" % (p["yes"], p["no"], p["unknown"]))
    print("  the gate: %s list (%s)" % (o.common.usd(d["gate_usd"]), "%s effective" % o.common.usd(d["gate_effective_usd"])
                                         if d["gate_effective_usd"] is not None else "effective unknown: no ratio"))
    print("  takeable (S7): %d confirmed, %d labelled; the fixes' runs %s" % (d["takeable"], d["labelled"], o.common.cost_text(d["run_usd"])))
    print("  land:    %s" % (", ".join("%s %d" % kv for kv in sorted(d["land"].items())) or "none"))
    out, rc = d.get("outcomes") or {}, d.get("recur") or {}
    print("  closed:  %d recovery, %d disposition" % (out.get("recovery", 0), out.get("disposition", 0)))
    print("  recur:   %d filed, %d commented" % (rc.get("filed", 0), rc.get("commented", 0)))
    for _, r in sorted(d["bound"]["repos"].items()):
        print("  bound:   %s%s" % (o.ops_bound.line(r), "" if r.get("armed") else " (not armed)"))
    if d["bound"]["events"]:
        print("  bound:   %s" % ", ".join("%s %d" % kv for kv in sorted(d["bound"]["events"].items())))
    return 0
