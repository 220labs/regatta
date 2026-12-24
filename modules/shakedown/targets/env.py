"""Env target: the environment's first host, up and signed in by `env build`; its organization holds the skiff and the queue."""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import math
import os
import signal
import sys
from pathlib import Path
from typing import Any

import shakedown_build as B
import shakedown_hosts as H
import shakedown_runner as R

QUEUE_HOME = "environment"
RED_DESTINATION = "logbook via the controller's bridge"
# Build roads a bare run selects; S23 adds each as its builder gets the organization's copy.
ROADS_BUILT: tuple[str, ...] = ()


class Driver(H.Node):
    """The first host. A run never launches or drops it: `env build` and `env drop` alone do, by the ledger."""

    def owns_guest(self, run: dict[str, Any]) -> bool:
        return False

    def seed_build(self, road: str, run: dict[str, Any]) -> None:
        raise R.Blocked("env build-%s is not implemented until test-env S23" % road)

    def start_build(self, road: str, run: dict[str, Any]) -> None:
        self.seed_build(road, run)


class Truth(R.LiveTruth):
    """The guest's state is the provider's word; the queue is the organization's logbook, read with its own token."""

    def __init__(self, env: B.Environment, *args: Any, **kwargs: Any) -> None:
        super().__init__("", *args, **kwargs)
        self.env = env

    def _incus_state(self) -> str:
        return self.env.hosts_made.status(self.node_name)

    def skiff_snapshot(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        keys = ("GH_TOKEN", "GIT_CONFIG_COUNT")
        auth = {k: v for k, v in self.env.forge.env.items() if k in keys or k.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))}
        return R._fetch_queue_snapshot(self.env.org + "/logbook", credential_env=auth)

    def landed(self, road: str, run: dict[str, Any]) -> list[tuple[str, Any, Any]]:
        raise R.Blocked("env build-%s landing reader joins in test-env S23" % road)


def first_host(args: argparse.Namespace, sdir: Path, cli: Any) -> tuple[B.Ledger, str]:
    """The standing ledger and its first host, or a refusal; nothing is written and nothing is reached. The ceiling no flag
    names is the environment's from here on, so a dry run prints the one a run takes."""
    if args.node or args.keep or args.reuse:
        raise cli.Refused("env runs on the ledger's first host as it stands; node, keep and reuse do not apply")
    try:
        ledger = B.standing(sdir.resolve())
        name = H.first(ledger.data)
        row = H.rows_of(ledger.data).get(name, {})
    except ValueError as e:
        raise cli.Refused(str(e)) from None
    if row.get("state") != "up":
        raise cli.Refused("%s is not up in the ledger: `env build --hosts 1` first" % name)
    held = ledger.data["commit"]
    if args.night_max is None:
        args.night_max = B.ceiling(cli)
    if args.tree is not None and cli._verify_tree_ref(cli.module_root().parents[1], args.tree) != held:
        raise cli.Refused("the environment runs commit %s: `env drop`, then build --tree %s" % (held[:9], args.tree))
    return ledger, name


def dry_run(args: argparse.Namespace, sdir: Path, cli: Any) -> str:
    ledger, name = first_host(args, sdir, cli)
    return "%s of %s (commit %s), as `env build` left it" % (name, ledger.data["org"], ledger.data["commit"][:9])


def run(args: argparse.Namespace, selected: list[tuple[str, Any]], sdir: Path, cli: Any) -> int:
    first_host(args, sdir, cli)   # before the lock's folder is made
    with contextlib.ExitStack() as held:
        try:
            held.enter_context(B.locked(sdir.resolve()))   # no build or drop moves the host under a run
        except ValueError as e:
            raise cli.Refused(str(e)) from None
        return run_locked(args, selected, sdir, cli)   # an error in here is the CLI's to name, never a refusal


def run_locked(args: argparse.Namespace, selected: list[tuple[str, Any]], sdir: Path, cli: Any) -> int:
    ledger, name = first_host(args, sdir, cli)
    wall_min, night_max, _ = cli._resolve_run_bounds(args, None)
    try:
        poll = float(os.environ.get("SHAKEDOWN_POLL_SECONDS", "60"))
    except ValueError:
        poll = math.nan
    if not math.isfinite(poll) or poll <= 0:
        raise cli.Refused("SHAKEDOWN_POLL_SECONDS must be a finite number > 0")
    env = B.Environment(cli, ledger)
    try:
        env.sign_in()
        node = Driver(env.hosts_made, name).pinned()
    except (B.Owed, R.Transport, R.Blocked) as e:
        sys.stderr.write("shakedown: env: %s\n" % e)
        return cli.EXIT_BLOCKED
    root, commit, now = cli.module_root().parents[1], ledger.data["commit"], dt.datetime.now(dt.timezone.utc)
    stamp = now.strftime("%Y%m%d-%H%M%S")
    record: dict[str, Any] = {
        "id": "sd-" + stamp, "target": "env", "status_context": R.status_context("env"), "red_destination": RED_DESTINATION,
        "tree": ledger.data["tree"], "sha": cli._tree_sha(root, commit), "commit": commit, "node": name, "reuse": True,
        "file_max": R.DEFAULT_FILE_MAX, "repo_arg": cli.skiff_repo_arg(env.org + "/skiff"),
        "probe_branch": "claude/%s/%s-sd-probe-%s" % (name, now.strftime("%Y-%m-%d"), stamp)}   # the date twice, as node's
    node.prepare_queue = env.hosts_made.setup(node).probe
    truth = Truth(env, name, root, node.ssh_dir, live_node=node, ssh_bin=node.ssh_bin, tree_ref=commit,
                  skiff_repo=env.org + "/skiff", live_queue_repo=cli._read_optional_config_file("wharf-runs/queue-repo"),
                  probe_branch=record["probe_branch"])
    prev_term = signal.signal(signal.SIGTERM, signal.SIG_IGN)   # as the node target: a TERM while the report is written waits
    try:
        return cli._run_live_scenarios(args, selected, sdir, node, truth, record, None, None, [], poll_s=poll,
                                       wall_min=wall_min, night_max=night_max)
    finally:
        signal.signal(signal.SIGTERM, prev_term)
