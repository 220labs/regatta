"""Node contents and skiff writes for shakedown; called only behind the CLI's attended guard."""
from __future__ import annotations

import base64
import datetime as dt
import importlib.machinery
import importlib.util
import json
import re
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import shakedown_runner as R

REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9][A-Za-z0-9._-]*$")
LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


def checked_repo(value: str | None) -> str:
    if not value or not REPO.fullmatch(value) or value.endswith(".git"):
        raise ValueError("shakedown/repo must name owner/repo, without .git")
    return value


def delivery_tool(root: Path) -> Any:
    path = root / "modules/lighthouse/bin/account-tokens"
    loader = importlib.machinery.SourceFileLoader("shakedown_delivery", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)  # cq: path-load reuse the selected checkout's delivery resolver and shared login facts
    return mod


def token_row(walk: dict[str, Any], label: str) -> dict[str, Any]:
    hits = [r for r in walk["accounts"] if r.get("label") == label and r.get("enabled", True)]
    if len(hits) != 1 or hits[0].get("provider", "claude") != "claude" or not hits[0].get("token_secret"):
        raise ValueError("shakedown/logins: %s must name one enabled Claude token row" % label)
    return hits[0]


def settings(cli: Any, node: str, hv: str, root: Path) -> dict[str, Any]:
    """Read only named inputs. Never copy a config tree or the live account walk wholesale."""
    repo = checked_repo(cli.read_config_key("repo"))
    labels = (cli.read_config_key("logins") or "").split()
    if not labels or any(not LABEL.fullmatch(x) for x in labels) or len(set(labels)) != len(labels):
        raise ValueError("shakedown/logins must name distinct Claude token login labels")
    walk = json.loads((cli.config_dir() / "lighthouse/accounts.json").read_text())
    selected = [{"label": label, "provider": "claude", "home": "~/.claude-" + label,
                 "token_secret": token_row(walk, label)["token_secret"]} for label in labels]
    required = {}
    for key in ("home", "wharf-runs/node/ssh-keys", "wharf-runs/node/user"):
        value = cli._read_config_path(cli.config_dir() / key, keep_lines=(key == "wharf-runs/node/ssh-keys"))
        if not value:
            raise ValueError("%s is required for shakedown" % key)
        required[key] = value
    return dict(repo=repo, node=node, hypervisor=hv, logins=labels, accounts=selected, values=required,
                provider=cli.read_config_key("provider") or "incus", size=cli.read_config_key("size") or cli.DEFAULT_SIZE,
                token_secret=cli.read_config_key("token-secret") or "shakedown.env:GH_TOKEN",
                granted_at=dt.datetime.now(dt.timezone.utc).isoformat())


def write_trial(cfg: Path, source: Path, data: dict[str, Any]) -> None:
    if cfg.exists() and any(p.is_symlink() for p in cfg.rglob("*") if p != cfg / "regatta/secrets"):
        raise ValueError("trial config contains a link outside its allow list")
    node = data["node"]
    values = dict(data["values"])
    values["wharf-runs/node/ssh"] = data["hypervisor"]
    prefix = "wharf-runs/nodes/" + node + "/"
    for k, v in dict(role="shakedown", ephemeral="yes", provider=data["provider"], size=data["size"],
                     overlay="shakedown-overlay", logins="\n".join(data["logins"]),
                     volumes="signins", acl="shakedown-out", carry=data["repo"].split("/")[-1]).items():
        values[prefix + k] = v
    for key, value in values.items():
        p = cfg / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(value + "\n")
    for key, obj in (("lighthouse/accounts.json", {"accounts": data["accounts"]}),
                     ("wharf/repos.json", {"repos": {data["repo"].split("/")[-1]: {"github": data["repo"]}},
                                          "scopes": {"skiff-trial": {"repos": [data["repo"].split("/")[-1]]}}})):
        p = cfg / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj) + "\n")
    p = cfg / "regatta/secrets"
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.is_symlink():
        p.symlink_to(source / "regatta/secrets", target_is_directory=True)


# What fails on the controller is shakedown's own: blocked, nothing filed, never a Regatta red (canary R8).
CONTROLLER_ERRORS = (OSError, ValueError, KeyError, ImportError, SyntaxError, subprocess.SubprocessError)

# The dispatch-queue states that hold or may hold a run: the smoke never cancels them, and holds the lane off.
LIVE_STATES = ("claimed", "waiting", "running", "transferring")
# What a sweep can claim: a foreign entry in one of these would run once the builds lane turns on.
CLAIMABLE_STATES = ("queued",)


class Setup:
    def __init__(self, node: Any, root: Path, commit: str, data: dict[str, Any]) -> None:
        self.node, self.root, self.commit, self.data = node, root, commit, data

    def tool(self) -> Any:
        # The controller's own delivery road, as the fleet's account-tokens delivers from the controller's checkout.
        try:
            return delivery_tool(self.root)
        except CONTROLLER_ERRORS as e:
            raise R.Blocked("sign-in delivery tool does not load on the controller: %s" % e) from None

    def secret(self, tool: Any, label: str, spec: str) -> tuple[Any, ...]:
        try:
            return tool.resolve_secret(label, spec)
        except CONTROLLER_ERRORS as e:
            raise R.Blocked("secret for %s does not resolve on the controller: %s" % (label, e)) from None

    def preflight(self) -> None:
        """Resolve every secret install needs before any launch; the values are not kept."""
        tool = self.tool()
        tok, _, _ = self.secret(tool, "skiff", self.data["token_secret"])
        # The guest's PUT_TOKEN refuses any other shape; a vault value it would refuse is the controller's, not a red.
        if not isinstance(tok, str) or not re.fullmatch(r"[A-Za-z0-9_]+", tok):
            raise R.Blocked("the skiff token in the vault is not a GitHub token's shape")
        for row in self.data["accounts"]:
            self.secret(tool, row["label"], row["token_secret"])

    def overlay_files(self) -> dict[str, str]:
        """The overlay as the tested commit holds it, never the controller's working tree."""
        base = "modules/shakedown/overlay/"
        try:
            r = subprocess.run(["git", "-C", str(self.root), "ls-tree", "-r", "-z", "--name-only", self.commit, "--", base],
                               stdin=subprocess.DEVNULL, capture_output=True, env=R._git_env(), timeout=R.GIT_TIMEOUT_S)
            names = [n for n in r.stdout.decode("utf-8").split("\0") if n] if r.returncode == 0 else []
        except (*CONTROLLER_ERRORS, UnicodeDecodeError) as e:
            raise R.Blocked("could not read the tested commit's overlay: %s" % e) from None
        if not names:
            raise R.Blocked("could not read the tested commit's overlay")
        return {n[len(base):]: R._tree_blob_text(self.root, self.commit, n) for n in names}

    def remote(self, command: str, feed: Any = None, private: bool = False) -> str:
        n = self.node
        if n._abort_check:
            n._abort_check()
        argv = [n.ssh_bin, "-F", str(n.ssh_dir / "ssh_config"), "-o",
                "UserKnownHostsFile=" + str(n.ssh_dir / "known_hosts"), "-o", "BatchMode=yes",
                "-o", "ConnectTimeout=%d" % R.SSH_TIMEOUT_S, n.node_name, command]
        kwargs = ({"stdin": subprocess.DEVNULL} if feed is None else
                  {"stdin": feed} if hasattr(feed, "read") else {"input": feed})
        try:
            r = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               timeout=n._effective_drive_timeout(), **kwargs)
        except (OSError, subprocess.TimeoutExpired):
            raise R.Transport("node preparation: ssh did not answer") from None
        if r.returncode:
            # A private remote's stderr could contain its input. Never return it or include it in a report.
            if r.returncode == 255:
                raise R.Transport("node preparation: ssh lost")
            raise RuntimeError("node preparation failed (exit %d)%s" %
                               (r.returncode, "" if private else ": " + r.stderr.decode(errors="replace")[-1000:]))
        return r.stdout.decode("utf-8")

    def python(self, script: str, data: Any, private: bool = False) -> str:
        return self.remote("python3 -c " + shlex.quote(script), json.dumps(data).encode(), private)

    @staticmethod
    def guest_step(step: str, send: Any, *args: Any, **kwargs: Any) -> str:
        # Every install step is shakedown's preparation, none Regatta's code under test: a failure is blocked,
        # never a red that files a bug. A private step's message already carries no stderr (remote()).
        try:
            return send(*args, **kwargs)
        except RuntimeError as e:
            raise R.Blocked("node preparation: %s failed (%s)" % (step, e)) from None

    def install(self) -> None:
        """Between launch and node-up: push precisely run.commit, then configure and deliver sign-ins."""
        files = self.overlay_files()
        tool = self.tool()
        skiff_tok, _, _ = self.secret(tool, "skiff", self.data["token_secret"])
        try:
            pack = tempfile.TemporaryFile(dir=self.node.trial_config.parent)
        except CONTROLLER_ERRORS as e:
            raise R.Blocked("could not stage the pack on the controller: %s" % e) from None
        with pack:
            try:
                r = subprocess.run(["git", "-C", str(self.root), "pack-objects", "--stdout", "--revs"],
                                   input=(self.commit + "\n").encode(), stdout=pack, stderr=subprocess.PIPE,
                                   env=R._git_env(), timeout=self.node._effective_drive_timeout())
            except CONTROLLER_ERRORS as e:
                raise R.Blocked("could not pack the tested commit on the controller: %s" % e) from None
            if r.returncode:
                raise R.Blocked("could not pack the tested commit on the controller")
            pack.seek(0)
            origin = '"$HOME/origins/regatta.git"'
            self.guest_step("the tree push", self.remote,
                            "mkdir -p \"$HOME/origins\" \"$HOME/projects\" && git init -q --bare " + origin +
                            " && git --git-dir=" + origin + " index-pack --stdin >/dev/null && git --git-dir=" + origin +
                            " update-ref refs/heads/main " + self.commit + " && git --git-dir=" + origin +
                            " symbolic-ref HEAD refs/heads/main && if [ ! -d \"$HOME/projects/regatta/.git\" ]; then git clone -q " +
                            origin + ' "$HOME/projects/regatta"; fi && git -C "$HOME/projects/regatta" fetch -q origin && ' +
                            'git -C "$HOME/projects/regatta" checkout -q -B main ' + self.commit, pack)
        spec = {k: self.data[k] for k in ("repo", "node", "logins", "granted_at")}
        self.guest_step("the overlay", self.python, PUT_OVERLAY, {"files": files, "spec": spec})
        self.guest_step("the skiff token", self.python, PUT_TOKEN, skiff_tok, private=True)
        for row in self.data["accounts"]:
            tok, mint, _ = self.secret(tool, row["label"], row["token_secret"])
            payload = dict(mode="deliver", kind="node", provider="claude", label=row["label"], home=row["home"],
                           sha256=tool.token_digest(tok), mint_ts=mint,
                           token_b64=base64.b64encode(tok.encode()).decode())
            self.guest_step("the sign-in for " + row["label"], self.python, tool.REMOTE_AGENT, payload, private=True)
        self.guest_step("the skiff clone", self.remote,
                        'set -a; . "$HOME/.config/regatta/regatta/.env"; set +a; '
                        'git config --global credential.helper "!gh auth git-credential"; '
                        'if [ ! -d "$HOME/projects/' + self.data["repo"].split("/")[-1] + '/.git" ]; then '
                        'gh repo clone ' + shlex.quote(self.data["repo"]) + ' "$HOME/projects/' +
                        self.data["repo"].split("/")[-1] + '"; fi')

    def probe(self, run: dict[str, Any]) -> None:
        self.node.sh("dispatch host off --lane builds")
        # 20-queue calls this before its own guarded block: whatever stops it from here leaves the lane off, said so.
        run.pop("queue_repos_opened", None)
        try:
            self._probe(run)
        except BaseException as e:  # cq: broad-except an interrupt too leaves the builds lane off, and the report says so
            why = str(e) or type(e).__name__
            if run.get("queue_repos_opened"):
                why += "; queue-repos names " + run["queue_repos_opened"]
            run.setdefault("lane_left_off", why)
            raise

    def _probe(self, run: dict[str, Any]) -> None:
        # Read/cancel every stale probe before any lane-on. A failed read or cancel leaves it off.
        listing = json.loads(self.node.sh("dispatch --queue --all --json"))
        if listing.get("unreadable"):
            raise R.Blocked("stale probe queue did not read; builds lane left off")
        for row in listing["entries"]:
            if row.get("state") == "done":
                continue
            branch = row.get("branch", "")
            if branch.startswith("claude/" + self.data["node"] + "/") and "-sd-probe-" in branch:
                if row.get("state") in LIVE_STATES:
                    raise R.Blocked("a stale probe is %s; builds lane left off: %s" % (row["state"], branch))
                cancel = "dispatch %s --repo %s --cancel" % (shlex.quote(branch), shlex.quote(run["repo_arg"]))
                try:
                    try:
                        self.node.sh(cancel)
                    except Exception:  # cq: broad-except one confirmed cancel retry; a second failure leaves the lane off
                        self.node.sh(cancel)
                except BaseException as e:  # cq: broad-except name the stale probe even if an interrupt cuts its first cancel
                    run["left_queued"] = branch
                    run["lane_left_off"] = str(e) or type(e).__name__
                    raise
            elif row.get("state") in CLAIMABLE_STATES + LIVE_STATES:
                # Any other entry that a claim could take or that runs (another node's leftover probe, a hand-put
                # build) would run once the lane turns on: name it and the cancel that clears it, lane left off.
                # A parked, relayed, landing or ended entry no sweep claims, so it holds nothing.
                raise R.Blocked("a queue entry not this run's is %s; builds lane left off: %s (clear it on the "
                                "node: dispatch %s --repo %s --cancel)"
                                % (row["state"], branch or row.get("key") or "?", shlex.quote(branch or "?"),
                                   shlex.quote(run["repo_arg"])))
        # --config closes repository eligibility before writing the queue home, whose path can start a sweep.
        # Once stale cancels hold and builds are off, the smoke alone opens this host to its skiff.
        # Both are shakedown's own preparation: a failure is blocked, never a red (canary R8).
        self.guest_step("the queue-repos opening", self.python, OPEN_REPOS, self.data["repo"].split("/")[-1])
        run["queue_repos_opened"] = self.data["repo"].split("/")[-1]
        self.guest_step("the probe branch", self.python, PUT_PROBE,
                        {"repo": self.data["repo"], "branch": run["probe_branch"]})

    def snapshot(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        tok, _, _ = self.secret(self.tool(), "skiff", self.data["token_secret"])
        return R._fetch_queue_snapshot(self.data["repo"], credential_env={
            "GH_TOKEN": tok, "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "credential.helper",
            "GIT_CONFIG_VALUE_0": "", "GIT_CONFIG_KEY_1": "credential.helper",
            "GIT_CONFIG_VALUE_1": "!gh auth git-credential"})


PUT_OVERLAY = r'''
import json, os, subprocess, sys
from pathlib import Path
data = json.load(sys.stdin)
base = Path.home() / "projects/shakedown-overlay"
# A kept guest (--reuse) holds the last commit's overlay: drop what this commit no longer has.
if base.is_dir():
    for old in base.rglob("*"):
        rel = old.relative_to(base).as_posix()
        if (old.is_file() or old.is_symlink()) and rel != "node.json" and rel not in data["files"]:
            old.unlink()
for key, value in data["files"].items():
    p = base / key
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(value)
(base / "node.json").write_text(json.dumps(data["spec"]))
subprocess.run(["bash", str(base / "bootstrap.sh"), "--config"], check=True)
'''

PUT_TOKEN = r'''
import json, os, re, sys
from pathlib import Path
value = json.load(sys.stdin)
if not re.fullmatch(r"[A-Za-z0-9_]+", value):
    raise SystemExit("invalid skiff token")
p = Path.home() / ".config/regatta/regatta/.env"
p.parent.mkdir(parents=True, exist_ok=True)
fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
os.fchmod(fd, 0o600)
with os.fdopen(fd, "w") as f:
    f.write("GH_TOKEN=" + value + "\n")
# bash reads this before its noninteractive early return; jobs get the same file through environment.d.
rc = Path.home() / ".bashrc"
line = 'set -a; . "$HOME/.config/regatta/regatta/.env"; set +a # shakedown token\n'
text = rc.read_text() if rc.exists() else ""
if line not in text:
    rc.write_text(line + text)
link = Path.home() / ".config/environment.d/10-shakedown.conf"
link.parent.mkdir(parents=True, exist_ok=True)
if not link.exists():
    link.symlink_to(p)
'''

OPEN_REPOS = r'''
import json, sys
from pathlib import Path
p = Path.home() / ".config/regatta/wharf-runs/queue-repos"
p.write_text(json.load(sys.stdin) + "\n")
'''

PUT_PROBE = r'''
import json, os, subprocess, sys, tempfile
from pathlib import Path
d = json.load(sys.stdin)
env = dict(os.environ)
for ln in (Path.home() / ".config/regatta/regatta/.env").read_text().splitlines():
    k, v = ln.split("=", 1)
    env[k] = v
def git(*args):  # cq: git-wrapper a script the guest runs, where no controller helper exists
    return subprocess.run(["git", *args], env=env, check=True, stdout=subprocess.DEVNULL)
with tempfile.TemporaryDirectory() as folder:
    git("clone", "-q", "https://github.com/" + d["repo"] + ".git", folder)
    git("-C", folder, "checkout", "-q", "-b", d["branch"])
    p = Path(folder) / "docs/handoff" / (d["branch"].split("/")[-1] + ".md")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# Queue smoke\nTask: synthetic queue probe; cancel before builds resume.\nTier: worker\n")
    git("-C", folder, "add", ".")
    git("-C", folder, "-c", "user.name=Skiff", "-c", "user.email=skiff@example.invalid", "commit", "-qm", "skiff: queue probe")
    git("-C", folder, "push", "-q", "origin", "HEAD")
'''


def skiff_tree(root: Path, dest: Path) -> None:
    shutil.copytree(root / "modules/shakedown/skiff", dest, dirs_exist_ok=True)
    # Shipped as `gitattributes`: a nested .gitattributes would hold every landing of this repo.
    (dest / "gitattributes").rename(dest / ".gitattributes")


def skiff_write(root: Path, state: Path, repo: str, token_spec: str, scratch: bool = False) -> str:
    tool = delivery_tool(root)
    tok, _, _ = tool.resolve_secret("skiff", token_spec)
    env = dict(R._git_env(), GH_TOKEN=tok)
    env.pop("GH_HOST", None)
    state.mkdir(parents=True, exist_ok=True)
    def call(*argv: str, cwd: Path | None = None) -> str:
        r = subprocess.run(list(argv), cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=120)
        if r.returncode:
            raise RuntimeError("skiff %s failed (exit %d)" % (argv[0], r.returncode))
        return r.stdout.strip()
    with tempfile.TemporaryDirectory(dir=state) as folder:
        p = Path(folder)
        git = ["git", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
               "-c", "user.name=Skiff", "-c", "user.email=skiff@example.invalid"]
        remote = "https://github.com/" + repo + ".git"
        if not scratch:
            if call(*git, "ls-remote", remote):
                raise ValueError("seed refuses a nonempty skiff; nothing reset")
            skiff_tree(root, p)
            call(*git, "init", "-q", "-b", "main", cwd=p)
            call(*git, "add", ".", cwd=p)
            call(*git, "commit", "-qm", "skiff: seed", cwd=p)
            call(*git, "push", "-q", remote, "main", cwd=p)
            return "seeded " + repo
        call(*git, "clone", "-q", remote, folder)
        branch = "sd-scratch-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
        call(*git, "checkout", "-q", "-b", branch, cwd=p)
        (p / "docs").mkdir(exist_ok=True)
        (p / "docs" / (branch + ".md")).write_text("Synthetic token reach probe.\n")
        call(*git, "add", ".", cwd=p)
        call(*git, "commit", "-qm", "skiff: scratch token probe", cwd=p)
        call(*git, "push", "-q", remote, "HEAD", cwd=p)
        url = call("gh", "pr", "create", "--repo", repo, "--head", branch, "--base", "main", "--draft",
                   "--title", "Synthetic token reach probe", "--body", "Shakedown scratch evidence.")
        call("gh", "pr", "ready", url, "--repo", repo)
        call("gh", "pr", "merge", url, "--repo", repo, "--rebase")
        verdict = json.loads(call("gh", "pr", "view", url, "--repo", repo, "--json", "state,mergedAt"))
        if verdict.get("state") != "MERGED" or not verdict.get("mergedAt"):
            raise RuntimeError("scratch pull request did not read merged: " + url)
        return url
