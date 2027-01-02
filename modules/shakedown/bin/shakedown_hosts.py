"""The environment's hosts (test-env S32): cloud guests made, brought up, signed in, read back and dropped, one by one.

Every host is a row of the ledger before the provider is asked for it, so a cut launch is found again and a drop
removes the ledger's hosts alone. yard-node runs under a config dir, a reach and a gcloud sign-in of the environment's
own, all in its state folder: the controller's config, its ssh and its gcloud account are never read for a host, bar
the keys named here.
"""
from __future__ import annotations

import base64
import contextlib
import functools
import hashlib
import ipaddress
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

import shakedown_env as E
import shakedown_node as N
import shakedown_runner as R

AGENT = "-agent"   # yard-node names a guest's own row `<node>-agent`, and the overlay must write the same
CARRY = ("regatta", "overlay", "vault", "skiff")
VENDORS = ("codex", "antigravity")
CLOUD_TIMEOUT_S = 180
OVERRIDES = ("CLAUDE_REPOS_JSON", "ACCOUNTS_FILE", "ACCOUNT_LOGINS", "TENANTS_FILE", "SECRETS_DIR")
# controller key, the node key it fills, its shape; the manifest's `hosts` holds a default for all but the first two
CLOUD_KEYS = (("env-project", "gcp-project", r"[a-z][a-z0-9-]{4,28}[a-z0-9]"),
              ("env-controller", "gcp-controller", r"\d{1,3}(?:\.\d{1,3}){3}/32"),
              ("env-zone", "gcp-zone", r"[a-z]+-[a-z]+[0-9]+-[a-z]"),
              ("env-machine", "gcp-machine", r"[a-z][a-z0-9-]+"),
              ("env-boot", "gcp-boot", r"[1-9][0-9]*GB"))


# Documentation addresses: the launch takes them, and so does the suite's controller.
SAMPLE_V4 = ipaddress.IPv4Network("198.51.100.0/24")


def public(cidr: str) -> bool:
    """CIDR is one address a guest could see the controller under, as the launch judges it (cloud-gcp.py), asked sooner."""
    try:
        net = ipaddress.IPv4Network(cidr)
    except ValueError:
        return False
    host = net.network_address
    return net.prefixlen == 32 and (host.is_global and not host.is_multicast or host in SAMPLE_V4)


class Owed(Exception):
    """A step only the owner's hands can take is missing."""


class Red(Exception):
    """The phase failed; nothing it did not make was touched."""


def rows_of(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The ledger's hosts. A ledger S21 wrote holds a count of none there; any other shape is no ledger of ours."""
    held = data.get("hosts") or {}
    if not isinstance(held, dict):
        raise ValueError("the ledger's hosts do not read as this version writes them; nothing touched")
    return held


def first(data: dict[str, Any]) -> str:
    """The first host: the overlay's host row without `-agent`."""
    node = data["spec"]["node"]
    return node[:-len(AGENT)] if node.endswith(AGENT) else node


def names(data: dict[str, Any], count: int) -> list[str]:
    """The names of COUNT hosts: the first, then each counted up from it."""
    if count and not data["spec"]["node"].endswith(AGENT):
        raise ValueError("this environment's overlay names its host %s, which no guest's own row is; `env drop`, then build" %
                         data["spec"]["node"])
    if count and not re.fullmatch(r"[a-z][a-z0-9-]*[a-z0-9]", first(data)):
        raise ValueError("a cloud host's name starts with a letter: set shakedown/env-node (a ledger that stands needs `env drop` first)")
    stem = re.sub(r"-1$", "", first(data))
    return [first(data)][:count] + ["%s-%d" % (stem, i) for i in range(2, count + 1)]


def dialled(state: Path) -> None:
    """Refuse a state folder no host could be reached from, before anything is made there: each host's reach lies under it,
    and yard-node takes no other character in that path (reach_ssh_config), on a drop as on a launch."""
    bad = next((c for c in str(state) if not (c.isalnum() or c in "._/+=:@,-")), "")
    if bad:
        raise ValueError("the state folder %s holds %r, and no host is reached or dropped from such a path: name a plain one with "
                         "--state-dir" % (state, bad))


def put(path: Path, text: str, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".put-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        os.fchmod(f.fileno(), mode)
        f.write(text)
    os.replace(tmp, path)


# The provider's words for a guest that will not run again by itself.
STOPPED = ("STOPPING", "STOPPED", "TERMINATED", "SUSPENDING", "SUSPENDED")


class Node(R.LiveNode):
    """One host over yard-node and ssh, as the node target drives its guest."""

    def __init__(self, hosts: "Hosts", name: str) -> None:
        super().__init__(name, hosts.cli.find_yard_node(), hosts.config, hosts.base / "reach" / name,
                         ssh_bin=os.environ.get("SHAKEDOWN_SSH", "ssh"))
        self.hosts = hosts
        self.ssh_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    def tool_env(self) -> dict[str, str]:
        # Each override the core or yard-node takes before the config dir would name production's own file here.
        env = {k: v for k, v in self.hosts.cloud_env().items() if k not in OVERRIDES}
        return {**env, "REGATTA_CONFIG": str(self.trial_config),
                "CLAUDE_REPOS_JSON": str(self.trial_config / "wharf/repos.json"),
                "YARD_NODE_SSH_CONFIG": str(self.ssh_dir / "ssh_config")}

    def pinned(self) -> "Node":
        """The reach with the host keys the provider vouched for (yard-node pins them), or a refusal: a token goes over it."""
        try:
            keys = (self.ssh_dir / (self.node_name + ".known_hosts")).read_text(encoding="utf-8")
        except OSError:
            keys = ""
        if not keys.strip():
            raise R.Blocked("%s has no host key pinned in %s, so no token is sent to it" % (self.node_name, self.ssh_dir))
        put(self.ssh_dir / "known_hosts", keys)
        return self


class Hosts:
    def __init__(self, cli: Any, ledger: Any, secret: Callable[[str], str]) -> None:
        self.cli, self.ledger, self.secret = cli, ledger, secret
        self.base, self.config = ledger.base, ledger.base / "config"
        self.data: dict[str, Any] = ledger.data
        self.key = self.base / "ssh/id_ed25519"

    @property
    def rows(self) -> dict[str, dict[str, Any]]:
        return rows_of(self.data)

    def standing(self) -> list[str]:
        return [n for n, row in self.rows.items() if row["state"] != "dropped"]

    # ------------------------------------------------ the provider

    def cloud_env(self) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLOUDSDK_", "GOOGLE_")) or k == "CLOUDSDK_PYTHON"}
        # As yard-node's adapter asks: a listing gcloud could read only in part fails, never reads as an absence.
        return {**env, "CLOUDSDK_CONFIG": str(self.base / "gcloud"), "CLOUDSDK_COMPUTE_ALLOW_PARTIAL_ERROR": "false",
                "CLOUDSDK_CORE_USER_OUTPUT_ENABLED": "true"}

    def gcloud(self, *args: str) -> str:
        try:
            r = subprocess.run(["gcloud", *args, "--quiet", "--format=json"], env=self.cloud_env(), stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=CLOUD_TIMEOUT_S)
        except (OSError, subprocess.SubprocessError) as e:
            raise R.Transport("gcloud %s did not answer (%s)" % (args[0], type(e).__name__)) from None
        if r.returncode:
            raise R.Transport("gcloud %s: %s" % (args[0], (r.stderr.strip().splitlines() or ["exit %d" % r.returncode])[-1]))
        if "Some requests did not succeed" in r.stderr:   # a short list is no absence; the property above is a hidden one
            raise R.Transport("gcloud %s answered only in part" % args[0])
        return r.stdout

    def activate(self) -> None:
        """Sign the environment's own gcloud folder in with its project's key. gcloud keeps the key there, private to this
        login, until `env drop` removes the state folder: `env check` and yard-node use that sign-in."""
        (self.base / "gcloud").mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            key = base64.b64decode(self.secret("env-project-secret"), validate=True)
            if json.loads(key)["type"] != "service_account":
                raise ValueError
        except (ValueError, KeyError, TypeError):
            raise Owed("step 4: shakedown/env-project-secret holds no service account key as one line of base64") from None
        with tempfile.TemporaryDirectory(dir=self.base) as folder:
            path = Path(folder) / "key.json"
            put(path, key.decode("utf-8"))
            self.gcloud("auth", "activate-service-account", "--key-file=" + str(path))

    def asked_for(self) -> dict[str, str | None]:
        """Each cloud key's value, from the controller's config or the manifest's defaults, unjudged; None where neither has one."""
        defaults = json.loads((self.cli.module_root() / "settings/env-manifest.json").read_text(encoding="utf-8"))["hosts"]
        return {key: self.cli.read_config_key(key) or defaults.get(key) for key, _, _ in CLOUD_KEYS}

    def settings(self) -> dict[str, str]:
        """The node keys that place a host, each judged."""
        out, asked = {}, self.asked_for()
        for key, node_key, shape in CLOUD_KEYS:
            value = asked[key]
            if not value:
                raise Owed("step 5: shakedown/%s is unset" % key)
            if not re.fullmatch(shape, value):
                raise ValueError("shakedown/%s does not read as a %s" % (key, node_key))
            out[node_key] = value
        if not public(out["gcp-controller"]):
            raise ValueError("shakedown/env-controller must be this machine's public IPv4 address as a /32, the one the hosts see; "
                             "%s is none" % out["gcp-controller"])
        for path in (self.cli.config_dir() / "wharf-runs/nodes").glob("*/gcp-project"):
            # As yard-node reads it: its first line that says anything, whatever follows, a byte order mark or not.
            if self.cli._read_optional_config_file("wharf-runs/nodes/%s/gcp-project" % path.parent.name) == out["gcp-project"]:
                raise ValueError("shakedown/env-project is the project of production's node %s; the environment needs one of "
                                 "its own" % path.parent.name)
        # The build nodes' templates (yard-node's gcp-nodes module) name their project once for all, or take gcp-state's.
        if self.cli._read_optional_config_file("wharf-runs/gcp-nodes/nodes"):
            for key in ("wharf-runs/gcp-nodes/project", "wharf-runs/gcp-state/project"):
                if self.cli._read_optional_config_file(key) == out["gcp-project"]:
                    raise ValueError("shakedown/env-project is the project of production's build nodes (%s); the environment "
                                     "needs one of its own" % key)
        return out

    def ready(self) -> None:
        """What a host needs, asked before the first repository is made: the keys, the tokens, a provider that answers."""
        cloud = self.settings()
        project = cloud["gcp-project"]
        self.tokens()
        self.activate()
        self.instances(project)
        # A row made under a zone that is none could never be let go: yard-node's drop asks that zone, and is refused.
        if cloud["gcp-zone"] not in {r["name"] for r in self.listed("zones", project)}:
            raise ValueError("shakedown/env-zone names no zone %s can use: %s" % (project, cloud["gcp-zone"]))

    def listed(self, kind: str, project: str) -> list[dict[str, Any]]:
        try:
            rows = json.loads(self.gcloud("compute", kind, "list", "--project=" + project))
        except R.Transport as e:
            today = self.cli.read_config_key("env-project")
            if today == project:
                raise
            raise R.Transport("%s; a host stands in %s, and shakedown/env-project-secret signs in for shakedown/env-project, now "
                              "%s: to read or drop it, set both back" % (e, project, today or "unset")) from None
        except ValueError:   # silence too: an empty list prints `[]`
            rows = None
        if not isinstance(rows, list) or any(not isinstance(r, dict) or not r.get("name") for r in rows):
            raise R.Transport("gcloud's %s do not read" % kind)
        return rows

    def instances(self, project: str) -> dict[tuple[str, str], str]:
        """PROJECT's instances by name and zone: the provider lets one name stand once in each zone."""
        return {(r["name"], str(r.get("zone") or "?").rsplit("/", 1)[-1]): str(r.get("status") or "?")
                for r in self.listed("instances", project)}

    def status(self, name: str) -> str:
        """The provider's word on the ledger's own NAME, in the zone it was launched in; empty where it is gone."""
        cloud = self.rows[name]["cloud"]
        return self.instances(cloud["gcp-project"]).get((name, cloud["gcp-zone"]), "")

    def disks(self, name: str, cloud: dict[str, str], held: list[str]) -> list[str]:
        """The sign-in disks NAME's row names once it launches under CLOUD: HELD's of other projects, and this one's. No drop
        deletes one, and yard-node refuses a launch while one stands in another zone, so that is said before the launch."""
        disk, project, zone = name + "-signins", cloud["gcp-project"], cloud["gcp-zone"]
        away = sorted({str(r.get("zone") or "?").rsplit("/", 1)[-1] for r in self.listed("disks", project) if r["name"] == disk} - {zone})
        if away:
            raise Owed("%s's sign-in disk stands in %s, and no launch makes a second one in %s: set shakedown/env-zone back, or, "
                       "where no sign-in on it is wanted, `gcloud compute disks delete %s --project=%s --zone=%s`; then build" %
                       (name, ", ".join(away), zone, disk, project, away[0]))
        return [d for d in held if " in %s, " % project not in d] + ["%s in %s, %s" % (disk, project, zone)]

    # ------------------------------------------------ a host's folder on the controller

    def configure(self) -> None:
        """The config dir yard-node runs under: the organization's repositories, its login labels, an ssh key of its own."""
        key = self.key
        if not key.with_suffix(".pub").is_file():
            shutil.rmtree(key.parent, ignore_errors=True)
            key.parent.mkdir(mode=0o700, parents=True)
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", self.data["org"], "-f", str(key)], check=True,
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        rows = [dict(label=label, provider="claude", home="~/.claude-" + label, token_secret="local")
                for label in self.data["logins"]]
        for name, text in {
                "home": str(self.cli.module_root().parents[1]) + "\n",
                "lighthouse/accounts.json": E.json_text({"accounts": rows}),
                "wharf/repos.json": E.json_text({"repos": {n: {"github": self.data["org"] + "/" + n} for n in CARRY},
                                                 "scopes": {}})}.items():
            put(self.config / name, text)

    def folder(self, name: str) -> None:
        """NAME's node folder, whole or made again. `add --role` takes one Claude login of a walk that holds several, so it
        meets one, and the fence's rest follows; the keys the provider needs come last and say the folder is whole. One
        written under other cloud settings than the ledger's is made again."""
        folder, row, key = self.config / "wharf-runs/nodes" / name, self.rows[name], self.key
        if all((folder / k).is_file() and (folder / k).read_text(encoding="utf-8").strip() == v for k, v in row["cloud"].items()):
            return
        self.configure()
        shutil.rmtree(folder, ignore_errors=True)
        put(folder / "logins", next(iter(self.data["logins"])) + "\n")
        self.tool(name, "yard-node add --node %s --role shakedown" % name)
        for field, text in {"logins": "\n".join(self.data["logins"]), "clones": "", "carry": "\n".join(CARRY), "overlay": "overlay",
                          "provider": "gcp", "user": "regatta", "gcp-identity": str(key),
                          "ssh-keys": key.with_suffix(".pub").read_text(encoding="utf-8").strip(), **row["cloud"]}.items():
            if field != "gcp-project":
                put(folder / field, text + "\n" if text else "")
        put(folder / "gcp-project", row["cloud"]["gcp-project"] + "\n")

    def tool(self, name: str, line: str) -> str:
        try:
            return Node(self, name).sh(line)
        except RuntimeError as e:
            # yard-node has one exit code for a refusal and for a provider that did not answer. One still silent when asked
            # again is Transport; one silent for a moment alone reads red here, in yard-node's own words, and a rerun resumes.
            try:
                self.instances(self.rows[name]["cloud"]["gcp-project"])
            except R.Transport as silent:
                raise R.Transport("%s; then %s" % (e, silent)) from None
            why = "" if not re.search(r"\bssh \S+ did not answer within\b", str(e)) else (
                "; its firewall lets in shakedown/env-controller alone, %s at this launch: check that it is still this machine's "
                "public address" % self.rows[name]["cloud"]["gcp-controller"])
            raise Red(str(e) + why) from None

    # ------------------------------------------------ the phases

    def stands(self, name: str) -> bool:
        """The provider's word on a host that was launched whole: it runs, or it is gone. A stopped one is neither, and one
        the provider is still starting or repairing is asked about again later."""
        status = self.status(name)
        if status and status != "RUNNING" and status not in STOPPED:
            raise R.Transport("%s is still %s: build again shortly" % (name, status))
        if status in STOPPED:
            raise R.Blocked("%s is %s, and a start gives it an address its reach does not know: delete the instance, then build "
                            "(or `env drop`)" % (name, status))
        return bool(status)

    def unlike(self, name: str) -> None:
        """Say which of today's cloud settings NAME, a host that stands, was not launched with. Nothing here applies one, and
        an unset key says nothing: a build that asks for no host needs none."""
        held, now = self.rows[name]["cloud"], self.asked_for()
        moved = ["shakedown/%s is %s, the host has %s" % (key, now[key], held.get(node_key) or "none")
                 for key, node_key, _ in CLOUD_KEYS if now[key] and now[key] != held.get(node_key)]
        old, zone, project = held.get("gcp-zone"), now["env-zone"], now["env-project"]
        # `disks` stops this host's launch on it, and no drop deletes one. Under another project key it is not named here: should
        # a disk of that name stand there too, `disks` says so at the launch.
        disk = "" if zone in (None, old) or project not in (None, held.get("gcp-project")) else (
            ". Its sign-in disk %s-signins stays in %s either way, and this host is not made in %s while it does: where no sign-in "
            "on it is wanted, delete that by hand too" % (name, old, zone))
        if moved:
            print("  ⚠ %s keeps the cloud settings it was launched with: %s. Set %s back, or delete the instance and build, or "
                  "`env drop`%s" % (name, "; ".join(moved), "it" if len(moved) == 1 else "them", disk), flush=True)

    def make(self, name: str) -> bool:
        """NAME stands; True where this pass made it. A launch cut before it answered is dropped, then made again: only
        yard-node can tell what of it stands, by its own marks. Its row stands until the next launch's takes its place, so a
        pass cut in between leaves a host `env check` still asks about."""
        row = self.rows.get(name)
        if row and row["state"] != "dropped":
            if row["state"] != "making":
                if self.stands(name):
                    self.unlike(name)
                    return False
                print("  ⚠ %s is gone from the project; it is made again" % name)
            self.clear(name)
        # Today's settings, whatever a launch that failed had: correcting them is how the next one gets through.
        cloud = self.settings()
        if name in {n for n, _ in self.instances(cloud["gcp-project"])}:
            raise Red("%s stands in the project and this ledger did not make it; nothing touched" % name)
        disks = self.disks(name, cloud, (row or {}).get("disks", []))
        self.data["hosts"] = {**self.rows, name: dict(state="making", cloud=cloud, disks=disks, since=int(time.time()))}
        self.ledger.save()
        self.folder(name)
        self.tool(name, "yard-node launch --node " + name)
        row = self.rows[name]
        row["state"] = "made"
        self.ledger.save()
        return True

    def clear(self, name: str) -> None:
        """What stands of NAME, dropped by yard-node's own marks under the settings it had, and read back as gone."""
        self.folder(name)
        self.tool(name, "yard-node drop --node " + name)
        if self.status(name):
            raise R.Transport("%s still stands after its drop" % name)

    def let_go(self, name: str) -> None:
        self.clear(name)
        row = self.rows[name]
        row["state"] = "dropped"
        self.ledger.save()
        print("  dropped %s; its sign-in disk, if one was made, is kept: %s" % (name, "; ".join(row["disks"])))

    def hosts(self, count: int) -> tuple[str, str]:
        wanted = names(self.data, count)
        for name in [n for n in self.standing() if n not in wanted]:
            # One never brought up, or gone from the project, would hold every later phase.
            if self.rows[name]["state"] != "up" or not self.stands(name):
                self.let_go(name)
            else:
                self.unlike(name)
        made = [n for n in wanted if self.make(n)]
        return ("made", ", ".join(made)) if made else ("ok", "%d stand" % len(self.standing()))

    def up(self) -> tuple[str, str]:
        """Each host brought up from the organization's copies. Its clones need the organization's token, and `up` a login
        signed in, so both are there first; the next phase delivers them again."""
        done = []
        for name in self.standing():
            row = self.rows[name]
            if row["state"] == "up":
                continue
            self.credentials(name)
            labels = " ".join("--label ~/.claude-%s=%s" % (label, label) for label in self.data["logins"])
            said = self.tool(name, "yard-node up --node %s %s" % (name, labels))
            fails = [ln.strip() for ln in said.splitlines() if R.UP_FAIL_RE.match(ln)]
            if fails:
                raise Red("%s: up ends with %d FAIL, first: %s" % (name, len(fails), fails[0]))
            row["state"] = "up"
            self.ledger.save()
            done.append(name)
        return ("made", ", ".join(done)) if done else ("ok", "every host is up")

    def logins(self) -> tuple[str, str]:
        """Each credential delivered again: a login's dir is wired only now that the host holds the core, and a token
        renewed in the vault since the last build reaches a host that is already up."""
        for name in self.standing():
            self.credentials(name)
        return "ok", "%d on each of %d" % (len(self.data["logins"]), len(self.standing()))

    def credentials(self, name: str) -> None:
        node = Node(self, name).pinned()
        setup = self.setup(node)
        try:
            setup.guest_step("the organization's token", setup.python, N.PUT_TOKEN, self.secret("env-token-secret"), private=True)
            # The clone unit runs under the user's manager, which reads environment.d only as it starts or reloads.
            setup.guest_step("the token's reload", setup.remote, "systemctl --user daemon-reload")
            self.deliver(node, "deliver")
        except (R.Transport, R.Blocked) as e:   # they name the step alone
            raise type(e)("%s: %s" % (name, e)) from None

    def setup(self, node: Node) -> Any:
        return N.Setup(node, self.cli.module_root().parents[1], self.data["commit"],
                       dict(node=node.node_name, repo=self.data["org"] + "/skiff"))

    def tokens(self) -> list[tuple[str, str, float]]:
        """(the environment's label, the token, its mint) a login the owner lent, by the controller's own walk."""
        tool = N.delivery_tool(self.cli.module_root().parents[1])
        out = []
        try:
            walk = json.loads((self.cli.config_dir() / "lighthouse/accounts.json").read_text(encoding="utf-8"))
            for label, source in self.data["logins"].items():
                token, mint, _ = tool.resolve_secret(source, N.token_row(walk, source)["token_secret"])
                out.append((label, token, mint))
        except (*N.CONTROLLER_ERRORS, TypeError, AttributeError) as e:   # the last two: a walk of another shape
            raise Owed("step 5: a login the ledger names: %s" % e) from None
        return out

    def deliver(self, node: Node, mode: str) -> None:
        """Each login sent to NODE, or read back there. What it raises names the login; the caller names the host."""
        tool, setup = N.delivery_tool(self.cli.module_root().parents[1]), self.setup(node)
        for label, token, mint in self.tokens():
            ask = dict(mode=mode, kind="node", provider="claude", label=label, home="~/.claude-" + label,
                       sha256=tool.token_digest(token), mint_ts=mint)
            if mode == "deliver":
                ask["token_b64"] = base64.b64encode(token.encode()).decode()
            try:
                word = json.loads(setup.python(tool.REMOTE_AGENT, ask, private=True).strip().splitlines()[-1])["status"]
            except (RuntimeError, ValueError, LookupError):
                word = "not as delivered" if mode == "check" else "refused"
            if word not in ("ok", "delivered"):
                raise (Red if mode == "check" else R.Blocked)("the sign-in for %s is %s" % (label, word))

    # ------------------------------------------------ the verdict

    def verdict(self, v: Any) -> None:
        """The surface map's rows a host proves (environment G13), each over every host the ledger holds."""
        up, org = self.standing(), self.data["org"]
        read: dict[str, dict[str, Any]] = {}
        silent: list[str] = []
        for name in up:
            try:
                setup = self.setup(Node(self, name).pinned())
                read[name] = json.loads(setup.python(READ, {"vendors": VENDORS}))
            except (*v.unread, ValueError) as e:
                silent.append("%s: %s" % (name, e))

        def judge(what: str, asks: dict[str, Callable[[], str]], mute: list[str]) -> None:
            """One row over ASKS, every one of them asked: a fault outranks an answer that did not read."""
            with v.group("twin", what) as row:
                bad, mute = [], list(mute)
                for n, ask in asks.items():
                    try:
                        why = ask()
                    except v.unread as e:
                        mute.append("%s: %s" % (n, e))
                        continue
                    if why:
                        bad.append("%s: %s" % (n, why))
                if mute and not bad:
                    raise R.Blocked("; ".join(mute))
                row(not bad, "; ".join(bad))

        def each(what: str, fault: Callable[[str, dict[str, Any]], str]) -> None:
            judge(what, {n: functools.partial(fault, n, got) for n, got in read.items()}, silent)

        def signed_in(name: str) -> str:
            try:
                self.deliver(Node(self, name).pinned(), "check")
            except Red as e:
                return str(e)
            return ""

        @functools.lru_cache(maxsize=None)
        def seen(project: str) -> dict[tuple[str, str], str] | R.Transport:
            """PROJECT's instances, or why they did not read: asked once, however many hosts stand there."""
            try:
                return self.instances(project)
            except R.Transport as e:
                return e

        def runs(name: str) -> str:
            cloud = self.rows[name]["cloud"]
            found = seen(cloud["gcp-project"])
            if isinstance(found, R.Transport):
                raise found
            status = found.get((name, cloud["gcp-zone"]), "gone")
            return "" if status == "RUNNING" else "it is " + status

        def asked(got: dict[str, Any], key: str) -> Any:
            """The host's answer to KEY, unless the command behind it timed out or could not run."""
            if key in got["unread"]:
                raise R.Blocked("its %s did not answer (%s)" % (key, got["unread"][key]))
            return got[key]

        def away(got: dict[str, Any]) -> str:
            found = sorted({x for x in got["repositories"] if not x.lower().startswith(org + "/")})
            return "it works on " + ", ".join(found) if found else "" if asked(got, "repositories") else "it names no repository"

        token = hashlib.sha256(self.secret("env-token-secret").encode()).hexdigest()
        judge("yard nodes", {n: functools.partial(runs, n) for n in up}, [])
        each("the config dir on every host", lambda n, got: "regatta check exits %s" % got["check"] if asked(got, "check") else
             "" if got["host"] == n + AGENT else "its host row is %s" % got["host"])
        each("secrets", lambda n, got: "" if got["credentials"] == {"GH_TOKEN": token} and not got["vault"] else
             "it holds other credentials than the organization's token")
        each("the dispatch host and the ops host", lambda n, got: "its dispatch host is %s" % got["dispatch"]
             if got["dispatch"] != self.data["spec"]["node"] else "" if org + "/logbook" in asked(got, "queue") else
             "its queue's home is %s" % (got["queue"] or "unanswered"))
        each("the tidy pass", lambda n, got: "yard-tidy.timer is %s" % got["tidy"] if asked(got, "tidy") != "active" else away(got))
        judge("Claude logins", {n: functools.partial(signed_in, n) for n in up}, [])
        # S23 gives the builders their clones and their sign-ins; until then the check is shown and decides nothing.
        for name, got in read.items():
            for vendor in VENDORS:
                code, last = got["builders"][vendor]
                v.rows.append(dict(group="host", what="%s: builder-host check %s" % (name, vendor),
                                   verdict="green" if code == 0 else "owed", got="" if code == 0 else last))

    # ------------------------------------------------ the drop

    def drop(self) -> int:
        """The ledger's hosts, before anything else goes: a guest left standing keeps its bill and its token. What stands in
        the project beside them is named and left."""
        up, code = self.standing(), 0
        for name in [n for n in self.rows if n not in up]:   # let go by a build, or by a drop that was cut
            print("  kept  %s's sign-in disk, if one was made: %s" % (name, "; ".join(self.rows[name]["disks"])))
        if not up:
            return 0
        gone = "; if its cloud project itself is gone, set the host's state to \"dropped\" in %s by hand and drop again" % self.ledger.path
        try:
            self.activate()
        except (Owed, R.Transport) as e:
            raise type(e)(str(e) + gone) from None
        for name in up:
            try:
                self.let_go(name)
            except (Red, R.Transport, R.Blocked, OSError, subprocess.SubprocessError) as e:
                print("  %s  %s: %s; its repositories stay until it is gone%s" % (
                    "FAIL" if isinstance(e, Red) else "owed", name, e, gone if isinstance(e, R.Transport) else ""))
                code = 1 if code == 1 or isinstance(e, Red) else 3   # the next one is tried: each keeps a bill of its own
        with contextlib.suppress(R.Transport):
            for project in sorted({self.rows[n]["cloud"]["gcp-project"] for n in up}):
                for other in sorted({n for n, _ in self.instances(project)} - set(self.standing())):
                    print("  left  %s stands in the project and this ledger did not make it" % other)
        return code


# What a host is asked, in one call: it answers names, exit codes and digests, never a credential. A tool that is missing
# answers 127, which is the host's own fault; one that times out or cannot start is under `unread`, by the answer it owes.
READ = r'''
import hashlib, json, os, re, subprocess, sys
from pathlib import Path
ask = json.load(sys.stdin)
home = Path.home()
cfg = home / ".config/regatta"
def text(p):
    try:
        return p.read_text().strip()
    except OSError:
        return ""
env, held, unread = dict(os.environ), {}, {}
for line in text(cfg / "regatta/.env").splitlines():
    key, _, value = line.partition("=")
    env[key] = value
    held[key] = hashlib.sha256(value.encode()).hexdigest()
core = Path(text(cfg / "home") or "/nonexistent")
def run(owes, *argv):
    try:
        r = subprocess.run([str(a) for a in argv], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           errors="replace", timeout=300)
    except FileNotFoundError as e:
        return 127, type(e).__name__
    except (OSError, subprocess.SubprocessError) as e:
        unread[owes] = type(e).__name__
        return None, "no answer (%s)" % type(e).__name__
    out, err = ([x.strip() for x in s.splitlines() if x.strip()] for s in (r.stdout, r.stderr))
    fails = [x for x in out + err if x.startswith("FAIL")]
    lines = out if out and r.returncode == 0 else out + err   # a warning beside an answer is not the answer
    return r.returncode, (fails or lines[-1:] or [""])[0][:300]
runs = core / "modules/wharf-runs/bin"
slug = lambda url: re.sub(r"^.*github\.com[:/]|\.git$", "", url)
names = [text(cfg / "wharf-runs/queue-repo"), text(cfg / "helm/logbook-repo")]
try:
    names += [str(r.get("github")) for r in json.loads(text(cfg / "wharf/repos.json"))["repos"].values()]
except (ValueError, KeyError, AttributeError, TypeError):
    names.append("(a registry that does not read)")
for git in sorted((home / "projects").glob("*/.git")):
    code, url = run("repositories", "git", "-C", git.parent, "config", "--get", "remote.origin.url")
    if code is not None:
        names.append(slug(url) if code == 0 else "(%s, which names no origin)" % git.parent.name)
print(json.dumps({
    "host": text(cfg / "wharf-runs/host"), "dispatch": text(cfg / "wharf-runs/dispatch-host"),
    "check": run("check", core / "modules/regatta/bin/regatta", "check")[0],
    "queue": run("queue", runs / "dispatch-queue", "home")[1], "credentials": held,
    "vault": os.path.lexists(cfg / "regatta/secrets"),
    "tidy": run("tidy", "systemctl", "--user", "is-active", "yard-tidy.timer")[1],
    "repositories": sorted(set(n for n in names if n)),
    "builders": {b: run("builders", runs / "builder-host", "check", b) for b in ask["vendors"]}, "unread": unread}))
'''
