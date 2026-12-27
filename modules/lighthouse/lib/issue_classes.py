"""Shared outage class table and close-outcome classifier (issue loop S13)."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
from typing import Any

TABLE_PATH = Path(__file__).resolve().with_name("issue_classes.json")


@lru_cache(maxsize=4)
def load_table(path: Any = None) -> dict[str, Any]:
    """Load and compile regexes from issue_classes.json once per process."""
    p = Path(path) if path else TABLE_PATH
    data = json.loads(p.read_text(encoding="utf-8"))
    compiled = [dict(row, _rx=re.compile(row["title_regex"])) for row in data["classes"]]
    return {
        "gate_rx": re.compile(data["gate_regex"]),
        "owner_gates": tuple(data["owner_gates"]),
        "g1_split_date": data["g1_split_date"],
        "classes": tuple(compiled),
        "dispositions": data.get("dispositions") or {},
    }


def classify_title(title: Any, table: Any = None) -> Any:
    """Return matching class dict from the table, or None for unclassed titles."""
    t = table or load_table()
    s = str(title or "").replace("\u200b", "")
    for row in t["classes"]:
        if row["_rx"].search(s):
            return row
    return None


def gate_of(title: Any, table: Any = None) -> Any:
    """Return S5 gate token from TITLE, or None."""
    t = table or load_table()
    m = t["gate_rx"].search(str(title or "").replace("\u200b", ""))
    return m.group(1) if m else None


def is_owner_class(cls: Any, title: Any, table: Any = None) -> bool:
    """True when the issue belongs to the owner (owner class or S5 owner gate)."""
    t = table or load_table()
    if cls and cls.get("whose") == "owner":
        return True
    g = gate_of(title, t)
    return bool(g and g in t["owner_gates"])


NON_MACHINE_LABELS = frozenset({"bug", "recurring", "contact", "deadman", "override", "budget", "overdraw"})


def should_mention(title: Any, table: Any = None) -> bool:
    """True when an issue of TITLE mentions the owner (issue loop S22, R18).

    An owner's class mentions; a machine's class files silent; a title the table
    does not class, or a table that does not read, mentions.
    """
    try:
        t = load_table() if table is None else table
        cls = classify_title(title, t)
        return cls is None or cls.get("whose") != "machine" or is_owner_class(cls, title, t)
    except (OSError, ValueError, KeyError, TypeError, re.error, RecursionError):
        return True


def is_machine_issue(title: Any, labels: Any = (), table: Any = None) -> Any:
    """Return matching class dict when TITLE/LABELS is a machine's-class outage issue, else None (issue loop S22)."""
    t = load_table() if table is None else table
    low = {str(x.get("name") if isinstance(x, dict) else x).lower() for x in (labels or ()) if x}
    if low & NON_MACHINE_LABELS:
        return None
    cls = classify_title(title, t)
    return cls if cls and cls.get("whose") == "machine" and not is_owner_class(cls, title, t) else None


def recur_subject(title: Any, cls: Any, table: Any = None) -> str:
    """Normalized recurrence subject matching recurrence.py's host/number/sha stripping."""
    s = re.sub(r"^stall on \S+: ", "", str(title or "").replace("\u200b", ""))
    if cls and cls.get("has_stall_suffix"):
        s = s.split(" · ")[0]
    s = re.sub(r"\b[0-9a-f]{7,40}\b", "", s)
    s = re.sub(r"\d+ ?(?:m|h|min|s)\b(?: ago)?", "", s)
    s = re.sub(r"\d+", "", s)
    return " ".join(s.split()).lower()


def key_sha(cls_id: str, subj: str) -> str:
    """The recurrence table's key of class CLS_ID and normalized subject SUBJ."""
    return hashlib.sha256(("%s\0%s" % (cls_id, subj)).encode("utf-8")).hexdigest()[:16]


def recur_key(title: Any, table: Any = None) -> tuple[Any, str, str]:
    """Return (cls_dict_or_none, normalized_subject, sha16) for TITLE."""
    t = table or load_table()
    cls = classify_title(title, t)
    subj = recur_subject(title, cls, t)
    return cls, subj, key_sha(cls["id"] if cls else "other", subj)


def recur_eligible(title: Any, labels: Any, table: Any = None) -> bool:
    """True when TITLE/LABELS represent a machine non-landing, non-bug outage opening."""
    t = table or load_table()
    low = {str(x.get("name") if isinstance(x, dict) else x).lower() for x in (labels or []) if x}
    if low & {"bug", "recurring", "contact"}:
        return False
    cls = classify_title(title, t)
    if cls is None or cls.get("landing"):
        return False
    return not is_owner_class(cls, title, t)


def _sorted_comments_newest(comments: Any) -> list[Any]:
    """Return comments ordered newest-first, supporting REST created_at and GraphQL createdAt (ties keep later input first)."""
    indexed = list(enumerate(comments or ()))
    indexed.sort(key=lambda ic: (str((ic[1] or {}).get("created_at") or (ic[1] or {}).get("createdAt") or ""), ic[0]), reverse=True)
    return [c for _, c in indexed if isinstance(c, dict)]


def _close_texts(issue: Any, comments: Any) -> tuple[list[str], list[str]]:
    """Candidate closing texts: (comments newest first, the body's last three lines newest first). Apart, so a
    close hint cached from an earlier pass's comment outranks the body: helm's follow-up stall issue ends its body
    "The class moved from X to Y", which reads as a disposition prefix but is the opening text, never a closer."""
    texts = []
    for c in _sorted_comments_newest(comments):
        body = str(c.get("body") or "").strip()
        if body:
            texts.append(body)
    body_lines = [ln.strip() for ln in str(issue.get("body") or "").splitlines() if ln.strip()]
    return texts, list(reversed(body_lines[-3:]))


def _prefixes_for(cls: Any, t: dict[str, Any]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    disp_cfg = t.get("dispositions") or {}
    disp_pfx = tuple((cls or {}).get("disposition_comment_prefixes") or ()) + tuple(disp_cfg.get("comment_prefixes") or ())
    if cls and cls.get("recovery_comment_prefixes"):
        rec_pfx = tuple(cls["recovery_comment_prefixes"])
    else:
        default_rec = ("Closed on proof:", "Closed by the queue's sweep", "Cleared", "Recovered:", "Published:")
        extra = tuple(p for row in t["classes"] for p in row.get("recovery_comment_prefixes") or ())
        rec_pfx = tuple(dict.fromkeys(default_rec + extra))
    return disp_pfx, rec_pfx


def hint_from_comments(cls_id: Any, comments: Any, table: Any = None) -> Any:
    """Inspect comments for a recovery/disposition closer marker and return [outcome, tag] or None."""
    t = table or load_table()
    cls = next((r for r in t["classes"] if r.get("id") == cls_id), None) if cls_id else None
    disp_pfx, rec_pfx = _prefixes_for(cls, t)
    for c in _sorted_comments_newest(comments):
        txt = str(c.get("body") or "").strip()
        if not txt:
            continue
        if any(txt.startswith(p) for p in disp_pfx):
            return ["disposition", txt.split(":", 1)[0].split()[0].lower()]
        if any(txt.startswith(p) for p in rec_pfx):
            return ["recovery", txt.split(":", 1)[0].split()[0].lower()]
    return None


def classify_close(issue: Any, comments: Any = (), table: Any = None, cached_hint: Any = None) -> tuple[str, Any, str]:
    """Classify a closed issue as ('recovery' | 'disposition', class_id, reason_tag)."""
    t = table or load_table()
    cls = classify_title(issue.get("title"), t)
    cid = cls["id"] if cls else None
    disp_cfg = t.get("dispositions") or {}
    if issue.get("state_reason") in (disp_cfg.get("state_reasons") or ()):
        return "disposition", cid, str(issue.get("state_reason"))
    disp_pfx, rec_pfx = _prefixes_for(cls, t)

    def judged(texts: list[str]) -> Any:
        for txt in texts:
            if any(txt.startswith(p) for p in disp_pfx):
                return "disposition", cid, txt.split(":", 1)[0].split()[0].lower()
            if any(txt.startswith(p) for p in rec_pfx):
                return "recovery", cid, txt.split(":", 1)[0].split()[0].lower()
        return None

    said, body_tail = _close_texts(issue, comments)
    got = judged(said)
    if got:
        return got
    if isinstance(cached_hint, (list, tuple)) and len(cached_hint) == 2 and cached_hint[0] in ("recovery", "disposition"):
        return str(cached_hint[0]), cid, str(cached_hint[1])
    return judged(body_tail) or ("disposition", cid, "person")
