"""provision — the node stands from zero, and its own up verdict is clean."""
from __future__ import annotations

from typing import Any

NEEDS: list[str] = []
TIMEOUT_MIN: int = 40
SPENDS: list[str] = []
TARGETS: list[str] = ["node", "env"]
WHY_NOT = {"live": "Production's hosts are not made from zero by a run."}


def drive(node: Any, run: dict[str, Any]) -> None:
    if not run.get("reuse"):
        node.sh("yard-node launch --node %s" % run["node"])
    node.sh("yard-node up --node %s" % run["node"])


def expect(truth: Any, run: dict[str, Any]) -> list[tuple[str, Any, Any]]:
    del run
    return [
        ("the guest's state, read from the hypervisor", truth.read("incus.state"), "RUNNING"),
        ("the up verdict's FAIL lines", truth.read("node.up_fails"), 0),
    ]
