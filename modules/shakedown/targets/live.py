"""Production's canary. All writes belong to a typed run; no node setup or host edits."""
from __future__ import annotations

import base64
import datetime as dt
import json
import math
import os
import re
import signal
import subprocess
import traceback
import types
import uuid
from pathlib import Path

import shakedown_runner as R
from shakedown_fence import FOLDER, judge

QUEUE_HOME = "production"
RED_DESTINATION = "logbook directly"
ROADS_BUILT = ("claude", "codex", "agy")


class CheckFailed(RuntimeError):
    """The remote tool ran and reported a failed setup check."""


def rows(text, ssh=None):
    """`SSH_ROW road` per line; a value bootstrap's table wrote one word a line is paired back into rows. With
    `ssh` (the `wharf-runs/ssh` text), each row must be a key there whose ssh alias is the key itself: one word
    is the ssh destination, dispatch's host and the queue's (lower-cased) claim host."""
    lines = [line.split("#", 1)[0].split() for line in text.splitlines()]
    lines = [words for words in lines if words]
    if lines and all(len(words) == 1 for words in lines):
        if len(lines) % 2:
            raise R.TargetError("live-rows takes SSH_ROW claude|codex|agy per line")
        lines = [lines[i] + lines[i + 1] for i in range(0, len(lines), 2)]
    peers = None
    if ssh is not None:
        peers = {}
        for line in ssh.splitlines():  # `<host>:<alias>` a line, as dispatch's peer_of reads it
            key, sep, alias = line.partition(":")
            key, alias = key.strip().lower(), alias.strip().lower()
            if sep and key and alias:
                peers[key] = alias
    result = []
    for words in lines:
        if len(words) == 2:
            words = [words[0].lower(), words[1]]
        if len(words) != 2 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", words[0]) or words[1] not in ROADS_BUILT:
            raise R.TargetError("live-rows takes SSH_ROW claude|codex|agy per line")
        if peers is not None and peers.get(words[0]) != words[0]:
            raise R.TargetError("live row %s must be a wharf-runs/ssh host whose ssh alias is its own name" % words[0])
        if words[0] in [r["row"] for r in result]:
            raise R.TargetError("duplicate live row: " + words[0])
        result.append(dict(row=words[0], road=words[1], slot=len(result) + 1))
    if not 1 <= len(result) <= 6:
        raise R.TargetError("live-rows must name 1..6 rows")
    return result


def per_row(selected, listed):
    """Keep one blocked row from suppressing another row on the same shared road."""
    expanded = []
    for name, mod in selected:
        road = name[len("build-"):] if name.startswith("build-") else None
        matching = [r for r in listed if road is None or r["road"] == road]
        for row in matching:
            def drive(driver, record, row=row, mod=mod):
                record["active_row"] = row["row"]
                mod.drive(driver, record)
            wrapped = types.SimpleNamespace(NEEDS=mod.NEEDS, SPENDS=mod.SPENDS, TARGETS=mod.TARGETS,
                                            TIMEOUT_MIN=mod.TIMEOUT_MIN, drive=drive, expect=mod.expect)
            expanded.append(("r%s-%s" % (row["slot"], name), wrapped))
        if not matching:
            expanded.append((name, mod))  # the driver reports a missing road blocked
    return expanded


PROBE_TIMEOUT = 660


class Driver:
    def __init__(self, root, listed, slug, queue_repo):
        self.root, self.listed, self.slug, self.queue_repo = root, listed, slug, queue_repo
        self.budget = None

    def set_timeout_budget(self, fn):
        self.budget = fn

    def call(self, argv, data=None, cleanup=False, check=False, timeout=60):
        remaining = self.budget() if self.budget and not cleanup else None
        if remaining is not None and remaining <= 0:
            raise R.LimitReached("live wall limit reached")
        try:
            p = subprocess.run(argv, cwd=self.root, input=json.dumps(data) if data is not None else "",
                               capture_output=True, text=True,
                               timeout=min(timeout, remaining) if remaining is not None else timeout)
        except subprocess.TimeoutExpired:
            if remaining is not None and remaining <= timeout:
                raise R.LimitReached("live wall limit reached") from None
            raise R.Transport("live command timed out: " + argv[0]) from None
        except OSError as e:
            raise R.Transport(str(e)) from None
        if p.returncode:
            if check and p.returncode == 1:
                raise CheckFailed((p.stdout + "\n" + p.stderr).strip() or "remote check failed")
            raise R.Transport((p.stderr or p.stdout).strip() or "live command failed")
        return p.stdout.strip()

    def api(self, path, data=None, cleanup=False):
        args = ["gh", "api", "repos/" + self.slug + "/" + path]
        if data is not None:
            args += ["--method", "POST", "--input", "-"]
        return json.loads(self.call(args, data, cleanup))

    def remote(self, row, module, tool, args):
        # `builder-host probe` runs the vendor road's whole pre-flight as the builder (agy's own bound is 300 s, the
        # root roads wait 600 s): 660 s covers it and the other probes, still capped by the wall budget
        timeout = PROBE_TIMEOUT if tool == "builder-host" and args[:1] == ["probe"] else 60
        return self.call(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", row,
                          R._node_exec_tool(module, tool, args)], check=tool in ("builder-host", "regatta"),
                         timeout=timeout)

    def setup(self, row, result=None):
        result = row.setdefault("setup", {}) if result is None else result
        vendor = "antigravity" if row["road"] == "agy" else row["road"]
        for verb in (("check",) if vendor == "claude" else ("check", "probe")):
            try:
                result[verb] = self.remote(row["row"], "regatta" if vendor == "claude" else "wharf-runs",
                                           "regatta" if vendor == "claude" else "builder-host",
                                           [verb] if vendor == "claude" else [verb, vendor])
            except CheckFailed as error:
                result[verb] = str(error)
                raise
            # an agy probe defers its model calls (`… (probe --with-model)`), which live never asks for: not owed here
            owed = [line.strip() for line in (result[verb] or "").splitlines() if line.split()[:1] == ["owed"]
                    and not line.rstrip().endswith("(probe --with-model)")]
            if verb == "probe" and owed:
                # builder-host probes only as root or the builder; any other login prints `owed` and exits 0
                raise R.Blocked("probe owed on %s (not run as the builder?): %s" % (row["row"], owed[0]))
        row["setup_ok"] = True
        return result

    def smoke(self, name, run):
        out = run.setdefault("smokes", {}).setdefault(name, [])
        for row in self.listed:
            if run.get("active_row") not in (None, row["row"]):
                continue
            road, host = row["road"], row["row"]
            if name == "builder-check":
                floor = self.remote(host, "wharf-runs", "dispatch-queue", ["start-floor", "--provider", road])
                values = dict(row=host, start_floor=floor)
                out.append(values)
                if floor != "low":
                    raise R.Blocked("row %s start floor is %s, needs low" % (host, floor))
                self.setup(row, values)
            else:
                tool = "agy" if road == "agy" else road
                values = {"version": self.call(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
                                                host, tool + " --version"])}
                out.append(dict(row=host, **values))

    def open_prs(self, cleanup=False):
        return json.loads(self.call(["gh", "pr", "list", "--repo", self.slug, "--state", "open", "--limit", "1000",
                                     "--json", "number,headRefName"], cleanup=cleanup))

    def seed_build(self, road, run):
        if run.get("unsafe_merge"):
            raise R.Blocked("previous merge escaped its slot; live builds stopped")
        selected = [r for r in self.listed if r["road"] == road and run.get("active_row") in (None, r["row"])]
        if not selected:
            raise R.Blocked("no listed live row for " + road)
        builds = run.setdefault("builds", [])
        for row in selected:
            slot = row["slot"]
            topic = "canary-%s-%s" % (slot, run["id"])
            branch = "claude/shakedown/%s-%s" % (run["date"], topic)
            prefix = "canary-%s-" % slot
            prs = self.open_prs()
            if len(prs) >= 1000 or any(R._branch_topic(p["headRefName"]).startswith(prefix) for p in prs):
                raise R.Blocked("row %s has an open canary pull request" % row["row"])
            floor = self.remote(row["row"], "wharf-runs", "dispatch-queue", ["start-floor", "--provider", road])
            if floor != "low":
                raise R.Blocked("row %s start floor is %s, needs low" % (row["row"], floor))
            if not row.get("setup_ok"):
                self.setup(row)
            path = FOLDER + "slot-%s.py" % slot
            value = run["id"]
            expected = 'def value():\n    return "%s"\n' % value
            brief = ("# Build %s\nTask: canary\nTier: worker\n\nChange only `%s`: make value() return `%s`.\n"
                     "Write exactly these UTF-8 source bytes, including the final newline:\n\n```python\n%s```\n\n"
                     "Its existing test must pass. Do not add CHANGELOG lines, learnings or other files.\n"
                     "Commit the slot, complete the build's checks and hand over for the normal landing.\n") % (topic, path, value, expected)
            # Record before the first write: interrupted/uncertain API calls still have an owned branch to clean.
            b = dict(row, branch=branch, topic=topic, path=path, expected=expected)
            builds.append(b)
            main = self.api("git/ref/heads/main")["object"]["sha"]
            tree = self.api("git/commits/" + main)["tree"]["sha"]
            seeded = self.api("git/trees", {"base_tree": tree, "tree": [dict(path="docs/handoff/%s-%s.md" %
                                  (run["date"], topic), mode="100644", type="blob", content=brief)]})["sha"]
            commit = self.api("git/commits", dict(message="shakedown: seed " + topic, tree=seeded, parents=[main]))["sha"]
            self.api("git/refs", dict(ref="refs/heads/" + branch, sha=commit))

    def start_build(self, road, run):
        for b in run["builds"]:
            if b["road"] != road or run.get("active_row") not in (None, b["row"]):
                continue
            args = [str(self.root / "modules/wharf-runs/bin/dispatch"), b["branch"], "--repo", str(self.root),
                    "--priority", "low"]
            if road == "claude":
                args += ["--on", b["row"], "--model", "sonnet", "--model-why", "exercise the Claude canary road"]
            else:
                # `canary` is this module's declared reason (settings/pin-reasons.json, for canary branches alone):
                # the build tests its listed row, so a demoted pin would test whichever builder claimed it
                args += ["--harness", road, "--pin", b["row"], "--why", "canary: test the owner's listed builder row"]
            b["dispatched"] = True
            b["scheduled_on"] = [b["row"]]  # before the call: a timeout can hide an accepted peer job
            self.call(args)

    def queue(self):
        snapshot = json.loads(self.call([str(self.root / "modules/wharf-runs/bin/dispatch"),
                                        "--queue", "--all", "--json"]))
        if snapshot.get("unreadable"):
            raise R.Transport("production queue is unreadable")
        return snapshot["entries"]

    def cancel(self, b):
        command = ["env", "DISPATCH_CANCEL_CONFIRM=1", str(self.root / "modules/wharf-runs/bin/dispatch"),
                   b["branch"], "--repo", str(self.root), "--cancel"]
        errors = []
        for destination in [None, *b.get("scheduled_on", [])]:
            try:
                self.call(command + (["--on", destination] if destination else []), cleanup=True)
            except R.Transport as error:
                errors.append(str(error))
        left = [e for e in self.queue() if e.get("branch") == b["branch"]]
        if any(e.get("state") not in ("done", "ended", "cancelled") for e in left):
            errors.append("cancel left a queued or claimed branch: " + b["branch"])
        if errors:
            raise R.Transport("; ".join(errors))

    def cleanup(self, run, results):
        for b in run.get("builds", []):
            try:
                entries = [e for e in self.queue() if e.get("branch") == b["branch"]]
                if any(e.get("state") in ("running", "claimed", "waiting") or e.get("running_on") for e in entries):
                    b["left_claimed"] = True
                    results.append(dict(name="claimed-" + str(b["slot"]), verdict="red", minutes=0,
                                        why="claimed entry remains its host's to clear: " + b["branch"], rows=[]))
                elif entries and all(e.get("state") in ("done", "ended", "cancelled") for e in entries):
                    pass  # settled: nothing to cancel, and an unreachable peer must not turn a green run red
                elif b.get("dispatched") or any(e.get("state") == "queued" for e in entries):
                    self.cancel(b)  # branch road only; never cancel by queue id
            except (R.Transport, RuntimeError, ValueError) as e:
                b["cleanup_error"] = str(e)
                results.append(dict(name="cleanup-" + str(b["slot"]), verdict="red", minutes=0, why=str(e), rows=[]))
            try:
                for p in self.open_prs(cleanup=True):
                    if p["headRefName"] == b["branch"]:
                        self.call(["gh", "pr", "close", str(p["number"]), "--repo", self.slug], cleanup=True)
            except (R.Transport, RuntimeError, ValueError) as e:
                b["cleanup_error"] = str(e)
                results.append(dict(name="cleanup-" + str(b["slot"]), verdict="red", minutes=0, why=str(e), rows=[]))


class Truth:
    def __init__(self, driver):
        self.driver = driver
        self.poll = 0
        self.terminal = False

    def smoke(self, name, run):
        values = run.get("smokes", {}).get(name, [])
        values = [v for v in values if run.get("active_row") in (None, v["row"])]
        if name == "builder-check":
            return [(v["row"] + " start floor", v["start_floor"], "low") for v in values]
        return [(v["row"] + " CLI version", bool(v["version"]), True) for v in values]

    def is_terminal(self, rows):
        return self.terminal

    def landed(self, road, run):
        self.terminal = False
        out = []
        entries = self.driver.queue()
        for b in [v for v in run["builds"] if v["road"] == road and run.get("active_row") in (None, v["row"])]:
            for e in entries:
                if e.get("branch") != b["branch"]:
                    continue
                if e.get("fallback_at"):
                    b["fallback_at"] = e["fallback_at"]
                    try:
                        self.driver.cancel(b)
                    except (R.Transport, R.LimitReached) as error:
                        b["cancel_error"] = str(error)
                history = [a for a in e.get("history", []) if a.get("kind", "").startswith("build:")]
                if history:
                    b["claimed_by"] = history[-1]["host"]
                    b["harness"] = history[-1]["kind"].split(":", 1)[1]
                if e.get("kind") != "finish":
                    b["claimed_by"] = e.get("running_on") or e.get("ran_on") or e.get("claimed_by") or b.get("claimed_by")
                    if not history:
                        b["harness"] = e.get("harness") or next((a for a in e.get("args", []) if a in ROADS_BUILT), "claude")
            if b.get("fallback_at"):
                # Queue evidence already proves R38's red; a later read must not turn it blocked.
                self.terminal = True
                return out + [(b["row"] + " fallback", True, False)]
            prs = json.loads(self.driver.call(["gh", "pr", "list", "--repo", self.driver.slug, "--head", b["branch"],
                                              "--state", "all", "--json", "number,mergedAt,mergeCommit,baseRefName"]))
            merged = next((p for p in prs if p.get("mergedAt")), None)
            claim = b.get("claimed_by")
            valid_claim = bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", claim or ""))
            out += [(b["row"] + " claimed", valid_claim if road == "claude" else claim == b["row"], True),
                    (b["row"] + " fallback", bool(b.get("fallback_at")), False),
                    (b["row"] + " merged PR", bool(merged), True)]
            if claim and road != "claude" and claim != b["row"]:
                self.terminal = True
            harness = "agy" if b.get("harness") == "antigravity" else b.get("harness")
            out.append((b["row"] + " harness", harness, road))
            if harness and harness != road:
                self.terminal = True
            if merged:
                b["pr"] = merged["number"]
                files = self.driver.api("pulls/%s/files?per_page=100" % b["pr"])
                changes = [(f["filename"], f["additions"], f["deletions"], "100644") for f in files]
                changes += [(f["previous_filename"], 0, 0, None) for f in files if f.get("previous_filename")]
                try:
                    blob = self.driver.api("contents/" + b["path"] + "?ref=main")
                except R.Transport as e:
                    if "404" not in str(e):
                        raise
                    blob = dict(type="missing", content="")
                content = base64.b64decode(blob["content"]).decode("utf-8")
                safe = (judge(b["branch"], changes, []) is None and len(files) < 100
                        and merged["baseRefName"] == "main" and blob.get("type") == "file")
                out += [(b["row"] + " merged diff confined", safe, True),
                        (b["row"] + " slot on main", content, b["expected"]),
                        (b["row"] + " queue settled", all(e.get("state") in ("done", "ended", "cancelled")
                         for e in entries if e.get("branch") == b["branch"]), True)]
                if not safe:
                    run["unsafe_merge"] = True
                    self.terminal = True
                if content != b["expected"]:
                    self.terminal = True
        return out


def run(args, selected, sdir, cli):
    if args.tree not in (None, "main") or args.keep or args.reuse or args.node:
        raise cli.Refused("live tests main only; node, keep and reuse do not apply")
    ssh = cli._read_config_path(cli.config_dir() / "wharf-runs/ssh", keep_lines=True) or ""
    listed = rows(cli.read_config_key("live-rows") or "", ssh)
    selected = per_row(selected, listed)
    queue_repo = cli._read_optional_config_file("wharf-runs/queue-repo")
    if not queue_repo:
        raise cli.Refused("live requires production wharf-runs/queue-repo")
    root = cli.module_root().parents[1]
    driver = Driver(root, listed, "", queue_repo)
    driver.slug = json.loads(driver.call(["gh", "repo", "view", "--json", "nameWithOwner"]))["nameWithOwner"]
    wall, cost, _ = cli._resolve_run_bounds(args, None)
    if cost is not None:
        raise cli.Refused("live has no spending reader yet; unset night-max")
    poll = float(os.environ.get("SHAKEDOWN_POLL_SECONDS", "60"))
    if not math.isfinite(poll) or poll <= 0:
        raise cli.Refused("live poll seconds must be finite and positive")
    now = dt.datetime.now(dt.timezone.utc)
    record = dict(id="sd-" + now.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6], date=now.strftime("%Y-%m-%d"),
                  target="live", status_context="shakedown/live", tree="main", red_destination=RED_DESTINATION,
                  sha=driver.api("git/ref/heads/main")["object"]["sha"], rows=listed, why={"kind": "task", "ref": "canary"})
    results = []
    previous = R.install_term_handler()
    try:
        results = R.run_scenarios(selected, driver, Truth(driver), record, poll_seconds=poll, wall_min=wall)
    except (KeyboardInterrupt, R.Interrupted) as e:
        record["interrupted"] = str(e) or type(e).__name__
        R._block_the_rest(selected, results, record["interrupted"])
    except Exception as e:  # cq: broad-except adapter errors must still clean up and persist the report
        record.update(error=str(e) or type(e).__name__, error_trace=traceback.format_exc())
        R._block_the_rest(selected, results, "shakedown's own error")
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        previous_int = signal.signal(signal.SIGINT, signal.SIG_IGN)
        driver.set_timeout_budget(None)
        try:
            driver.cleanup(record, results)
            md = R.write_report(cli.runs_dir(sdir, "live") / record["id"], record, results)
            if args.out:
                R.write_report(Path(args.out).expanduser(), record, results)
            print(md, end="")
        finally:
            signal.signal(signal.SIGTERM, previous)
            signal.signal(signal.SIGINT, previous_int)
    return cli._run_exit(record, results)
