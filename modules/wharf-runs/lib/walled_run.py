"""A walled Codex run: a council arm on a confidential scope its allowlist names (council-papers-walled).

What holds the scope's text (codex's events, its log, the reply) is written in the arm's folder beside its box, which the
council keeps in the scope's own scratch folder, behind the scope's wall. The record in harness's runs folder, open to every
session, keeps the run's state and Codex's own error line alone. bin/harness_adapters/codex.py's, the only caller."""
from __future__ import annotations

import json
import os


def files(req: dict, cwd: str, base: str) -> dict:
    """The record's keys for a walled run (REQ's `walled`, harness's research_guard), {} for any other: CWD is the copy in
    `<arm>/box/`, BASE the record's path without its suffix."""
    if not req.get("walled"):
        return {}
    at = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(cwd))), os.path.basename(base))
    return {"walled": True, "events": at + ".jsonl", "log": at + ".log", "reply": at + ".reply.md"}


def command(item: dict) -> dict:
    """One command_execution event as a record keeps it."""
    return {"command": str(item.get("command") or "")[:2000], "exit_code": item.get("exit_code"), "status": item.get("status")}


def commands(events: str | None, cap: int) -> list:
    """The first CAP commands of a walled run, from its own event log: for the answer council reads."""
    out: list = []
    try:
        with open(events or "", errors="replace") as f:
            for line in f:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                item = e.get("item") if isinstance(e, dict) and e.get("type") == "item.completed" else None
                if isinstance(item, dict) and item.get("type") == "command_execution":
                    out.append(command(item))
    except OSError:
        return out[:cap]
    return out[:cap]


def off(rec: dict, fence) -> bool:
    """REC is a walled run and this caller is outside its scope: no list or status shows it. FENCE: the adapter's reader of
    the core. A core with no such rule, and a record that names no folder to judge, show none either."""
    if not rec.get("walled"):
        return False
    try:
        return not rec.get("cwd") or bool(fence()._common().council_run_why(rec["cwd"]))
    except Exception:   # noqa: BLE001  # cq: broad-except a wall that cannot be asked holds
        return True
