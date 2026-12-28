"""Node target: the existing guest, its skiff and truth readers; reds cross the controller's bridge."""
from __future__ import annotations

import argparse
import datetime as dt
import math
import os
import signal
from pathlib import Path
from typing import Any

import shakedown_runner as R

QUEUE_HOME = "skiff"
RED_DESTINATION = "logbook via the controller's bridge"
# Build roads a bare run selects; S5 adds "claude", S9 "codex" and "agy" as each road becomes real.
ROADS_BUILT: tuple[str, ...] = ()


class Driver(R.LiveNode):
    """The node's drive adapter; the real build roads join in S5 and S9."""

    def seed_build(self, road: str, run: dict[str, Any]) -> None:
        raise R.Blocked("node build-%s is not implemented until test-env %s" % (road, "S5" if road == "claude" else "S9"))

    def start_build(self, road: str, run: dict[str, Any]) -> None:
        self.seed_build(road, run)


class Truth(R.LiveTruth):
    def landed(self, road: str, run: dict[str, Any]) -> list[tuple[str, Any, Any]]:
        raise R.Blocked("node build-%s landing reader joins in test-env S5/S9" % road)


def run(
    args: argparse.Namespace,
    selected: list[tuple[str, Any]],
    sdir: Path,
    cli: Any,
) -> int:
    wall_min, night_max, mem_floor = cli._resolve_run_bounds(args, None)
    hv = cli.read_config_key("hypervisor")
    if not hv:
        raise cli.Refused("shakedown/hypervisor is unset under %s" % (cli.config_dir() / "shakedown"))
    cli.validate_alias(hv)
    node_name = cli.validate_node_name(args.node or cli.read_config_key("node") or cli.DEFAULT_NODE)
    ssh_bin = os.environ.get("SHAKEDOWN_SSH", "ssh")
    skiff_repo = cli.read_config_key("repo")
    live_queue_repo = cli._read_optional_config_file("wharf-runs/queue-repo")
    raw_poll = os.environ.get("SHAKEDOWN_POLL_SECONDS", "60")
    try:
        poll_s = float(raw_poll)
    except ValueError:
        raise cli.Refused("SHAKEDOWN_POLL_SECONDS must be a number, got %r" % (raw_poll,)) from None
    # 0 is the fixture road's simulated clock; on the live road it would count R16's minutes as polls and turn
    # the wall and night limits off, so a live run takes a real interval only
    if not math.isfinite(poll_s) or poll_s <= 0:
        raise cli.Refused("SHAKEDOWN_POLL_SECONDS must be a finite number > 0, got %r" % (raw_poll,))
    repo_arg = cli.skiff_repo_arg(skiff_repo)
    selected_names = [name for name, _ in selected]
    if "queue" in selected_names and (not skiff_repo or not repo_arg):
        raise cli.Refused("shakedown/repo must be set under %s when running the queue scenario" % (cli.config_dir() / "shakedown"))
    yard_bin = cli.find_yard_node()
    tree_root = cli.module_root().parents[1]
    tree_commit = cli._verify_tree_ref(tree_root, args.tree)
    data = cli._node_settings(node_name, hv, tree_root)
    now_utc = dt.datetime.now(dt.timezone.utc)
    run_id = "sd-" + now_utc.strftime("%Y%m%d-%H%M%S")
    run: dict[str, Any] = {
        "id": run_id,
        "target": "node",
        "status_context": R.status_context("node"),
        "red_destination": RED_DESTINATION,
        "tree": args.tree,
        "sha": cli._tree_sha(tree_root, tree_commit),
        "commit": tree_commit,
        "node": node_name,
        # The topic carries the date too: dispatch-queue's key (`<repo>--<topic>`) drops the branch's date, and its
        # log keeps 14 days, so a time-only topic would share a key with an earlier night's probe at that time.
        "probe_branch": "claude/%s/%s-sd-probe-%s" % (
            node_name, now_utc.strftime("%Y-%m-%d"), now_utc.strftime("%Y%m%d-%H%M%S")
        ),
        "file_max": R.DEFAULT_FILE_MAX,
        "reuse": bool(args.reuse),
    }
    if repo_arg:
        run["repo_arg"] = repo_arg
    trial_cfg, ssh_dir = cli.node_state(sdir, node_name)
    created_dirs = [d for d in (trial_cfg, ssh_dir) if not d.exists()]
    trial_cfg.mkdir(parents=True, exist_ok=True)
    ssh_dir.mkdir(parents=True, exist_ok=True)
    node = Driver(node_name, yard_bin, trial_cfg, ssh_dir, ssh_bin=ssh_bin)
    setup = cli._prepare_node(node, tree_root, tree_commit, data)
    truth = Truth(
        hv,
        node_name,
        tree_root,
        ssh_dir,
        live_node=node,
        ssh_bin=ssh_bin,
        tree_ref=tree_commit,
        skiff_repo=skiff_repo,
        live_queue_repo=live_queue_repo,
        probe_branch=run["probe_branch"],
    )
    node.set_launch_precheck(lambda: truth.read("incus.state"))
    truth.skiff_snapshot = setup.snapshot
    mem_sampler = R.LiveMemorySampler(hv, ssh_bin=ssh_bin)

    def _stop_guest(reason: str) -> tuple[bool, str]:
        del reason
        # R19 stops the run's own guest: a sample taken before this run's launch began (its precheck read no guest
        # of that name) or a --reuse would stop a guest an earlier --keep run left, whose precheck blocks this run
        if not (node.owns_guest(run) or node.launch_begun):
            return False, "not stopped: %s is not this run's guest" % node_name
        return cli.stop_ephemeral_guest(hv, node_name, ssh_bin=ssh_bin)

    def _drop_guest(reason: str) -> tuple[bool, str]:
        del reason
        return cli.drop_live_guest(node, node_name, ssh_dir, trial_cfg)

    monitor = R.MemoryMonitor(mem_sampler.sample, floor_mib=mem_floor, stop_guest=_stop_guest)
    # SIGTERM (a job's timeout) becomes an exception the runner catches: the guest is dropped and the report written.
    # Ignored around the run, so the runner's handler hands back SIG_IGN and a TERM while the report is written waits
    prev_term = signal.signal(signal.SIGTERM, signal.SIG_IGN)
    try:
        return cli._run_live_scenarios(args, selected, sdir, node, truth, run, monitor, _drop_guest, created_dirs,
                                   poll_s=poll_s, wall_min=wall_min, night_max=night_max)
    finally:
        signal.signal(signal.SIGTERM, prev_term)

