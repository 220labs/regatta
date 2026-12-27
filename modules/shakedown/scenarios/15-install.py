"""install — regatta check is clean on the node and every hook file in the tree is wired."""
from __future__ import annotations

from typing import Any

NEEDS: list[str] = ["provision"]
TIMEOUT_MIN: int = 5
SPENDS: list[str] = []
TARGETS: list[str] = ["node", "env"]
WHY_NOT = {"live": "The daily production check already reads its installed hooks."}


def drive(node: Any, run: dict[str, Any]) -> None:
    del node, run


def expect(truth: Any, run: dict[str, Any]) -> list[tuple[str, Any, Any]]:
    del run
    tree_hooks = truth.read("tree.hooks")
    wired = truth.read("node.hooks_wired")
    if isinstance(tree_hooks, list) and isinstance(wired, list):
        missing: list[str] | None = sorted(set(tree_hooks) - set(wired))
    else:
        missing = None
    return [
        ("`regatta check` on the node, its exit", truth.read("node.regatta_check"), 0),
        ("tree hook files discovered", bool(tree_hooks) if isinstance(tree_hooks, list) else False, True),
        ("tree hook files missing from the node's wired hooks", missing, []),
    ]
