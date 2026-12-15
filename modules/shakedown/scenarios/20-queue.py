"""queue — an entry is put on the skiff's own queue ref, read back queued, and cancelled. No model."""
from __future__ import annotations

from typing import Any

NEEDS: list[str] = ["provision"]
TIMEOUT_MIN: int = 5
SPENDS: list[str] = []
TARGETS: list[str] = ["node", "env"]
WHY_NOT = {"live": "A put, lane switch and cancel would move production's lanes."}


def drive(node: Any, run: dict[str, Any]) -> None:
    prepare = getattr(node, "prepare_queue", None)
    if prepare is not None:
        prepare(run)
    repo_flag = (" --repo %s" % run["repo_arg"]) if run.get("repo_arg") else ""
    cancel = "dispatch %s%s --cancel" % (run["probe_branch"], repo_flag)
    lane_on = "dispatch host on --lane builds"
    node.sh("dispatch host off --lane builds")
    cancel_tried = False
    try:
        node.sh("dispatch %s%s --queue-only" % (run["probe_branch"], repo_flag))
        cancel_tried = True
        node.sh(cancel)
    except BaseException as first:  # cq: broad-except the lane stays off until the probe entry is cancelled
        if not isinstance(first, Exception):
            # Ctrl-C or SIGTERM (the runner's Interrupted): the probe is cancelled before the run ends
            _cancel_on_interrupt(node, run, cancel, lane_on)
            raise
        # The entry may still be queued: reopening the builds lane would let a sweep claim it and start a model
        # build from a scenario that spends nothing. Cancel (again, where one was tried); the lane reopens only once
        # a cancel holds. Each story is a new error of the first one's kind, never a change to the first: it may be
        # the memory monitor's one shared trip, whose words later scenarios' reasons read.
        said = "the cancel failed again" if cancel_tried else "the cancel failed"
        try:
            node.sh(cancel)
        except Exception as again:  # cq: broad-except keep the first error's kind and name the second
            raise _same_kind(first, "%s; %s (%s): the builds lane is left off, %s possibly queued" % (
                first, said, again, run["probe_branch"])) from None
        try:
            node.sh(lane_on)
        except Exception as e:  # cq: broad-except a failed restore is named beside the first error, never instead
            if e is first:  # the run aborted (R19): no node command but cleanup runs, so the lane stays off
                raise _same_kind(first, "%s; the builds lane is left off" % first) from None
            raise _same_kind(first, "%s; the builds lane did not turn on again (%s)" % (first, e)) from None
        raise
    node.sh(lane_on)


def _same_kind(first: BaseException, msg: str) -> BaseException:
    """A new error of the first one's kind, or a RuntimeError where that kind takes more than a message."""
    try:
        return type(first)(msg)
    except TypeError:
        return RuntimeError(msg)


def _cancel_on_interrupt(node: Any, run: dict[str, Any], cancel: str, lane_on: str) -> None:
    """The run is ending: cancel the probe, reopen the lane once it holds, name in the report what is left."""
    try:
        node.sh(cancel)
    except BaseException as e:  # cq: broad-except the interrupt goes on; the report names the probe left queued
        run["left_queued"] = "%s (its cancel failed: %s)" % (run["probe_branch"], e)
        return
    try:
        node.sh(lane_on)
    except BaseException as e:  # cq: broad-except the interrupt goes on; the report names the lane left off
        run["lane_left_off"] = str(e)


def expect(truth: Any, run: dict[str, Any]) -> list[tuple[str, Any, Any]]:
    del run
    return [
        ("the ref's moves for the key, in order", truth.read("queue.moves"), ["put", "removed"]),
        ("entries left under the key", truth.read("queue.entries"), 0),
        ("entries on the live fleet's ref that name the skiff", truth.read("live.queue.skiff_entries"), 0),
    ]
