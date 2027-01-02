"""careen's writing adapters, called by careen_roll's live tick. No burst file is changed.

The caller owns `locked()` from before reading config, ledger and fleet until after its last row. It checks desk,
session and arm before using Hands: `careen tick` reaches these writes on the desk alone: armed, or to settle a node caught mid-roll. Switch outcomes include a fresh read:
exit 0 alone proves neither ownership nor a lift. A timed-out write is uncertain, never blindly retried here.
careen_roll owns the roll, its row ordering, emptiness/proof gates and renewal heartbeat. Each call is bounded; the tick as a whole is not.
"""
import contextlib
import fcntl
import hashlib
import json
import time

import burst_live
import careen as rule
import careen_live as live

GROUP_WRITES = {"recreate": "recreate-instances", "stop": "stop-instances", "start": "start-instances"}


class Busy(Exception):
    """Another tick owns the stable lock inode."""


@contextlib.contextmanager
def locked(root=None, heal_ledger=True):
    """Nonblocking, process-held lock; never unlink it. Live callers heal before folding; dry ticks heal only their log.
    HEAL_LEDGER None heals neither: the live tick calls `mend` itself, as it has leases to keep where that fails."""
    root = live.state_dir() if root is None else root
    root.mkdir(parents=True, exist_ok=True)
    with (root / "careen.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            raise Busy("another tick holds careen.lock") from e
        if heal_ledger is not None:
            mend(root, heal_ledger)
        yield root


def mend(root, ledger=True):
    """Mend the torn last line of the ticks' log, and of the LEDGER first, or raise. The caller holds careen.lock."""
    for name in (("ledger", "ticks") if ledger else ("ticks",)):
        live.heal(root / ("careen-%s.jsonl" % name))


class Hands:
    """The configured roster alone. Methods raise on a bad call or lost local state; remote failures return a reason.
    All files are careen's: the roll's rows and a durable alarm outbox; burst supplies only generic file helpers."""

    def __init__(self, common, cfg, root):
        self.common, self.cfg, self.root = common, cfg, root

    def node(self, name):
        node = next((n for n in self.cfg["nodes"] if n["name"] == name), None)
        if node is None:
            raise ValueError("no roster node %s" % name)
        return node

    def row(self, name, event, **fields):
        self.node(name)
        try:
            live.write_row(self.root / "careen-ledger.jsonl", dict(fields, at=time.time(), node=name, event=event))
        except OSError as e:   # the event says how far the move came: its switch goes before a `failed` or an ending row
            raise OSError("its `%s` row: %s" % (event, e)) from e

    def switches(self):
        """Ask again after a stale answer; act on no cached, missing or unreadable switch read."""
        exe = self.common.tool("dispatch")
        if not exe:
            return None, "dispatch is not installed here"
        for _ in range(2):
            sw, why = live.ask_json([exe, "host", "--json"], live.FLEET_S)
            why = why or rule.switches_unread(self.cfg, sw)
            if not why and (sw.get("offline", True) is not None or sw.get("unreadable", True) is not None):
                why = "the lane switches did not answer now"
            if not why:
                return sw, None
        return None, why

    def hosts(self):
        """Fresh hosts rows read; act on no cached, offline or unreadable hosts answer."""
        exe = self.common.tool("dispatch-queue")
        if not exe:
            return None, "dispatch-queue is not installed here"
        for _ in range(2):
            got, why = live.ask_json([exe, "hosts", "get"], live.FLEET_S)
            why = why or live.unread(self.cfg, "hosts", got)
            if not why and (not isinstance(got.get("rows"), dict) or got.get("offline") is not None or got.get("unreadable") is not None):
                why = "the hosts' rows did not answer now"
            if not why:
                return got, None
        return None, why

    def switch(self, name, move):
        """(ok, why, switches). Renewal needs both marked leases still live just before writing. A person's on or off
        calls it off without a write. CAS protects a person's off in the remaining seconds; S3 cannot fence their on.
        After a lift, ok means both lanes actually read on; a person's remaining off is returned as still held.
        A hold is written once per lane, as the queue refuses a write over both where a person holds one: ok means no
        lane is left open or on any off that ends, careen's lease or a person's `--for`, and at least one is careen's hold."""
        if move not in ("lease", "renew", "hold", "lift", "call-off"):
            raise ValueError("no switch move %s" % move)
        node = self.node(name)
        exe = self.common.tool("dispatch-queue")
        if not exe:
            return False, "dispatch-queue is not installed here", None
        sw, why = self.switches()
        if why:
            return False, why, sw
        lanes = rule.lane_words(name, sw, self.cfg["marker"], time.time())
        if move == "renew" and set(lanes.values()) != {"lease"}:
            return False, "lease lost: a lane is no longer under careen's lease", sw
        if move == "lease":   # builders inherit off:NODE during an intact lease; only acquisition judges their own holds
            for r in node["rows"]:
                words = rule.lane_words(r, sw, self.cfg["marker"], time.time())
                if any(w != "on" for w in words.values()):
                    return False, "%s: a lane is held or unread" % r, sw
        verb = "on" if move in ("lift", "call-off") else "off"
        args = [exe, "switch", verb, name]
        args += ["--for", "30m", "--why", self.cfg["marker"]] if move in ("lease", "renew") else ["--only-why", self.cfg["marker"]]
        said = [live.run(args + more, live.FLEET_S) for more in ([["--lane", x] for x in rule.LANES] if move == "hold" else [[]])]
        rc, _, err = next((s for s in said if s[0] != 0), said[0])
        sw, why = self.switches()   # even a refusal (2), unreadable (4), not written (6), or unknown write is read back
        words = rule.lane_words(name, sw, self.cfg["marker"], time.time()) if not why else {}
        ends = rule.ending(name, sw, self.cfg["marker"], time.time()) if move == "hold" and not why else []
        if ends:
            return False, "a person's off ends by itself: %s" % ", ".join(ends), sw
        if move == "hold" and "hold" in words.values() and set(words.values()) <= {"hold", "other"}:
            return True, None, sw   # a refused lane is a person's off: it stays off without careen
        if rc != 0:
            return False, "switch %s: %s%s" % (move, "no answer" if rc is None else "exit %s" % rc,
                                               ": " + (why or err.strip())[:200] if why or err.strip() else ""), sw
        if why:
            return False, why, sw
        want = "on" if verb == "on" else "hold" if move == "hold" else "lease"
        ok = set(words.values()) == {want}
        return ok, None if ok else "still held" if verb == "on" else "the switch no longer holds careen's %s" % want, sw

    def group(self, name, move, read=True):
        """(gcloud's list of per-instance rows, why). Only the group's three proved verbs, never plain-instance writes or
        repair settings. Verify its complete membership first. The verbs return once the request is accepted, which is no
        proof: S12/S6 read the group and boot afterwards. READ false: the caller has just read that membership itself."""
        if move not in GROUP_WRITES:
            raise ValueError("no group move %s" % move)
        node = self.node(name)
        got, why = live.group(self.cfg, node) if read else (True, None)
        if why or not got:
            return None, why or "its group did not read"
        return live.gcloud(self.cfg, node, "instance-groups", "managed", GROUP_WRITES[move], node["group"],
                           "--instances=" + node["instance"])

    def ssh(self, name, script, timeout=live.SSH_S, cancel=None):
        """(ok, output lines). S12/S13 supply the empty-node sync/clean scripts; no node script is guessed here."""
        word, lines = live.ssh_try(self.node(name), script, timeout=timeout, cancel=cancel)
        return word == "ok", lines

    def alarms(self):
        """Load the outbox whole; a lost file is empty only on first use, an unreadable one refuses."""
        path = self.root / "careen-alarms.json"
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            if path.is_symlink():
                raise
            return {}
        if not isinstance(obj, dict) or any(not isinstance(k, str) or not isinstance(v, dict)
                or not isinstance(v.get("body"), str) or not rule.number(v.get("at")) or not isinstance(v.get("title"), str)
                or not isinstance(v.get("sent"), bool) or not rule.number(v.get("since"))
                or not isinstance(v.get("node"), str) or not isinstance(v.get("key"), str) for k, v in obj.items()):
            raise ValueError("careen's alarm outbox does not read")
        return obj

    def queue_alarm(self, name, key, since, body):
        """Persist before a terminal ledger row. The move key and roll/boot identity deduplicate repeated failed ticks;
        times within SAME_BOOT are one boot, as the cloud's start and the kernel's own word for it differ by seconds.
        No remote call here: an unavailable logbook cannot delay the hold. Return the stable operation id."""
        self.node(name)
        if not rule.number(since):
            raise ValueError("an alarm needs its roll or boot time")
        alarms = self.alarms()
        for op, rec in alarms.items():
            if (rec["node"], rec["key"]) == (name, key) and abs(rec["since"] - since) <= rule.SAME_BOOT:
                return op
        op = "careen-" + hashlib.sha256(json.dumps([name, key, float(since)]).encode()).hexdigest()[:32]
        alarms[op] = {"at": time.time(), "node": name, "key": key, "since": since,
                      "title": "Careen: %s: %s" % (name, key), "body": body, "sent": False}
        burst_live.save(self.root / "careen-alarms.json", alarms)
        return op

    def flush_alarms(self):
        """Retry the durable outbox, looking up the same operation before every POST (including after a lost receipt).
        Call after the roll's writes, under its lock. Returns pending reasons; no failed filing is marked sent."""
        alarms, pending = self.alarms(), []
        for op, rec in alarms.items():
            if rec["sent"]:
                continue
            try:
                path = self.common.tool("ask")
                if path is None:
                    raise ValueError("helm's ask is absent")
                ask = self.common.load_source("ask_for_careen", str(path))
                since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(rec["at"] - 60))
                repo, why = ask.logbook()
                if not repo:
                    raise ValueError(why)
                issue, why = ask.issue_by_op(repo, op, since)
                if why:
                    raise ValueError(why)
                if not issue:
                    issue, why = ask.issue_open(rec["title"], rec["body"], labels=("bug",), mention=False, repo=repo, op=op, since=since)
                if not issue:
                    raise ValueError(why)
                rec["sent"] = True
                burst_live.save(self.root / "careen-alarms.json", alarms)
            except Exception as e:   # cq: broad-except a broken logbook keeps its durable pending operation for another tick
                pending.append("%s: %s" % (op, e))
        return pending
