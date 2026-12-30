"""The node's allowlisted config and Claude hook wiring. No production values or secrets."""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path


GUARDS = ("/checkpoint.py", "/secrets_guard.py")


def write(path: Path, value: str) -> None:
    """Whole or not at all: node-up re-runs `--config` on a live host, whose readers must never meet an empty key.
    A link is replaced by a plain file, never written through; a plain file keeps its mode."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(".%s.%d.tmp" % (path.name, os.getpid()))
    try:
        draft.write_text(value, encoding="utf-8")
        if path.is_file() and not path.is_symlink():
            draft.chmod(path.stat().st_mode & 0o7777)
        os.replace(draft, path)
    finally:
        if os.path.lexists(draft):
            draft.unlink()


def schedule(tree: Path, cfg: Path, home: Path) -> int:
    # The core's markers, then the two a headless session carries without them. No terminal is asked for: a person's
    # setup over ssh may have none.
    if (any(os.environ.get(k) for k in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED",
                                        "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"))
            or os.environ.get("CLAUDE_CODE_SESSION_ATTENDED") == "0"):
        raise ValueError("--schedule requires an attended environment setup")
    clock = tree / "modules/wharf-runs/bin/clock"
    if not clock.is_file():
        raise ValueError("--schedule needs %s, which this tree lacks; nothing was scheduled" % clock)
    env = dict(os.environ, HOME=str(home), REGATTA_CONFIG=str(cfg), REGATTA_HOME=str(tree),
               CLAUDE_REPOS_JSON=str(cfg / "wharf/repos.json"),
               WHARF_RUNS_SCHEDULE_BESIDE_OVERLAY="1", PLUMB_USAGE_ON_DARWIN="1")
    jobs = [("wharf-runs", "--schedule"), ("helm", "--schedule"), ("helm", "--schedule-backlog"),
            ("keel", "--schedule"),
            # Off a Mac with the export, as node-up loads it: the same label, so this one would replace that.
            ("plumb", "--schedule-usage", *(() if sys.platform == "darwin" else ("--export",)))]
    # Mirror is a two-host surface (S27). Its installer refuses without a configured peer.
    mirror = cfg / "wharf/transcript-mirror"
    if mirror.is_file() and any(line.split("#")[0].strip() for line in mirror.read_text().splitlines()):
        jobs.append(("wharf", "--schedule"))
    for module, *flags in jobs:
        subprocess.run(["sh", str(tree / "modules" / module / "install.sh"), *flags], env=env,
                       stdin=subprocess.DEVNULL, check=True, timeout=300)
    if sys.platform != "darwin":
        env.setdefault("CLOCK_LAUNCHCTL", str(tree / "modules/wharf-runs/bin/systemd-launchctl"))
    health = ["/usr/bin/env", "REGATTA_CONFIG=" + str(cfg), "REGATTA_HOME=" + str(tree),
              "CLAUDE_REPOS_JSON=" + str(cfg / "wharf/repos.json"),
              "bash", str(tree / "modules/lighthouse/bin/health")]
    subprocess.run([sys.executable, str(clock), "schedule", "health",
                    "--run", shlex.join(health),
                    "--trigger", "daily", "--time", "04:10", "--launchd", "--label", "dev.regatta.shakedown.health"],
                   env=env, stdin=subprocess.DEVNULL, check=True, timeout=300)
    return 0


def wire_hooks(overlay: Path, cfg: Path, home: Path, spec: dict, tree: Path) -> None:
    hooks = {}
    for fallback in sorted((overlay / "hooks").glob("*.json")):
        module = fallback.stem
        manifest = tree / "modules" / module / "hooks/hooks.json"
        data = json.loads((manifest if manifest.is_file() else fallback).read_text())
        for event, entries in data["hooks"].items():
            for entry in entries:
                item = json.loads(json.dumps(entry))
                for hook in item["hooks"]:
                    hook["command"] = hook["command"].replace("${CLAUDE_PLUGIN_ROOT}", str(tree / "modules" / module))
                    # As the fleet's overlay wires them: the two PreToolUse guards fail closed.
                    if event == "PreToolUse" and any(g in hook["command"] for g in GUARDS):
                        hook["onFailure"] = "block"
                hooks.setdefault(event, []).append(item)
    # The fleet's Stop also runs keel's paste-paths over every reply; no module manifest names a bin/ tool.
    hooks.setdefault("Stop", []).append({"hooks": [{"type": "command", "command":
                                                    'python3 "%s" --stop-hook' % (tree / "modules/keel/bin/paste-paths")}]})
    dirs = {home / ".claude"} | {home / (".claude-" + label) for label in spec["logins"]}
    walk = json.loads((cfg / "lighthouse/accounts.json").read_text())
    outside = []   # refused after every other dir is wired, so one bad row leaves no login without its guards
    for row in walk["accounts"]:
        if row.get("provider", "claude") == "claude":
            path = row.get("home", "")
            if path.startswith("~/"):
                path = str(home / path[2:])
            if path:
                folder = Path(path)
                if not folder.is_absolute():
                    folder = home / folder
                if not folder.resolve().is_relative_to(home.resolve()):
                    outside.append(row.get("label") or path)
                    continue
                dirs.add(folder)
    # The rules speak of the environment's vault and overlay checkouts, which S3's plain node has not.
    rules = sorted((overlay / "rules").glob("*.md")) if (overlay / "environment.json").is_file() else []
    for folder in dirs:
        settings = folder / "settings.json"
        data = json.loads(settings.read_text()) if settings.exists() else {}
        data["hooks"] = hooks
        data["env"] = {**data.get("env", {}), "CLAUDE_CODE_SESSIONEND_HOOKS_TIMEOUT_MS": "30000"}
        write(settings, json.dumps(data, indent=2) + "\n")
    # Only once every login has its guards. The default dir goes first: lighthouse links another login's `rules` to
    # its folder, and that link dangles until the folder is made.
    default, faults = home / ".claude", []
    for folder in (default, *sorted(dirs - {default})):
        try:
            copy_rules(folder / "rules", rules)
        except (OSError, ValueError) as error:
            faults.append("rules not copied into %s: %s" % (folder, error))
    if outside:
        faults.append("walked Claude home is outside the environment host's home, left unwired: " + ", ".join(outside))
    if faults:
        raise ValueError("; ".join(faults))


RULES_MANIFEST = ".shakedown-rules"


def copy_rules(folder: Path, rules: list) -> None:
    """Each rule is a copy, never a link: a session left out the test's links to files outside its project (CLI
    2.1.355, external imports not approved), and a login dir's own link was not probed. A manifest inside `rules`
    (node-up's empty login dir allows that folder alone) names what `--hooks` installed, so a rule the overlay drops
    leaves at the next one; it is written before the copies too, naming old and new, so a run cut short strands none.
    A file of the login's own under another name stays; one under an overlay rule's name is the overlay's."""
    manifest = folder / RULES_MANIFEST
    names = {rule.name for rule in rules}
    listed = set()
    if manifest.is_file() and not manifest.is_symlink():
        listed = {n for n in manifest.read_text().splitlines() if n and "/" not in n and n.endswith(".md")}
    if rules:
        write(manifest, "".join(n + "\n" for n in sorted(listed | names)))
    for name in sorted(listed - names):
        gone = folder / name
        if gone.is_dir() and not gone.is_symlink():
            print("shakedown overlay: %s is a folder, left in place" % gone, file=sys.stderr)
        elif os.path.lexists(gone):
            gone.unlink()
    for rule in rules:
        write(folder / rule.name, rule.read_text())
    if rules or listed:
        write(manifest, "".join(n + "\n" for n in sorted(names)))


def keep_lane(cfg: Path, values: dict) -> None:
    """A later pass (node-up's, when the overlay moves) keeps the lane bring-up opened; a first config, or one that
    moves the queue home, closes it. A paused node holds `off` as its queue home, so the home the lane belongs to is
    recorded beside it, and the pause is written back: no open lane ever stands beside a live home meanwhile."""
    opened, queue, record = (cfg / "wharf-runs" / name for name in ("queue-repos", "queue-repo", ".queue-repos-home"))
    table = values["wharf-runs/queue-repo"]
    lines = [line.strip() for line in queue.read_text().splitlines() if line.strip()] if queue.is_file() else []
    installed = lines[0] if lines else ""   # as dispatch-queue and node-up read it: the first line, `off` in any case
    belongs = record.read_text().strip() if record.is_file() else installed
    if opened.is_file() and belongs == table:
        values["wharf-runs/queue-repos"] = opened.read_text().rstrip("\n")
    if installed.lower() == "off":
        values["wharf-runs/queue-repo"] = "off"
    values["wharf-runs/.queue-repos-home"] = table


def grant(cfg: Path, home: Path, granted_at: str, environment: bool) -> None:
    """The landing switch, once per grant in an environment: node-up re-runs `--config` when the overlay clone
    moves, and a person's `autofinish disarm --landings` must hold. The record is written after the switch, so a
    first config cut short arms at the next one; a new `granted_at` in the spec arms again. S3's plain node
    writes the switch every time, as before."""
    record = cfg / "shakedown/.landings-granted"
    if environment and record.is_file() and record.read_text().strip() == granted_at:
        return
    write(home / ".local/state/autofinish/landings", json.dumps({"by": "shakedown", "ts": granted_at}) + "\n")
    if environment:
        write(record, granted_at + "\n")


def render(verb: str, overlay: Path, cfg: Path, home: Path) -> int:
    spec = json.loads((overlay / "node.json").read_text())
    tree = home / "projects/regatta"
    repo, host = spec["repo"], spec["node"]
    key = repo.split("/")[-1]
    rows = [{"label": label, "provider": "claude", "home": str(home / (".claude-" + label)),
             "token_secret": "local"} for label in spec["logins"]]
    if verb == "--config":
        values = {
            "home": str(tree), "regatta/overlay": str(overlay), "regatta/owner": "skiff-owner",
            "regatta/guarded": "", "regatta/log-dir": str(home / "logs/regatta"),
            "regatta/projects": str(home / "projects"), "wharf-runs/host": host,
            "wharf-runs/queue-repos": "", "wharf-runs/queue-repo": repo,
            "wharf-runs/label-prefix": "dev.regatta.shakedown", "wharf-runs/run-cap": host + ":2",
            "wharf-runs/node/logins": "\n".join(spec["logins"]), "helm/logbook-repo": repo,
            "helm/mention": "skiff-nobody", "keel/node-lookout": "off",
            "lighthouse/hosts": host, "aurora/host": host,
            "wharf-runs/clock-labels": "dev.regatta.*",
            "wharf-runs/clock-scripts": "\n".join(("dev.regatta.shakedown.*", "dev.regatta.autofinish",
                                                   "dev.regatta.helm.ask-poll",
                                                   "dev.regatta.helm.backlog", "dev.regatta.keel.lookout-watch",
                                                   "dev.regatta.wharf.transcript-mirror")),
            "wharf-runs/clock-workspace": str(home / "projects"), "wharf-runs/clock-jobs": "",
        }
        # Declared module keys must exist under an overlay. Empty values grant no peer, vault, page or runner.
        for k in ("lighthouse/vault", "wharf-runs/orca-pairs", "wharf-runs/ssh", "wharf-runs/dispatch-host",
                  "wharf-runs/public-repos", "wharf-runs/load-max", "wharf-runs/load-margin", "wharf/ci-runner-ssh",
                  "wharf/ci-runner-labels", "helm/people", "helm/talk-url", "helm/talk-hosts"):
            values[k] = ""
        environment = overlay / "environment.json"
        if environment.is_file():
            fields = {**json.loads(environment.read_text()), "overlay": str(overlay),
                      "vault": str(home / "projects/vault")}
            table = json.loads((overlay / "values.json").read_text())
            for k, value in table.items():
                values[k] = ((overlay / value[1:]).read_text().rstrip("\n") if value.startswith("@")
                             else value.format_map(fields))
            keep_lane(cfg, values)
            # node-up writes a host's own row before this runs: a second host keeps its own, not the spec's first one.
            row = cfg / "wharf-runs/host"
            own = row.read_text().split() if row.is_file() else []
            if own:
                values.update({"wharf-runs/host": own[0], "wharf-runs/run-cap": own[0] + ":2"})
            registry = json.loads((overlay / "repos.json").read_text())
            rows = json.loads((overlay / "accounts.json").read_text())["accounts"]
            for row in rows:
                row["home"] = str(home / row["home"])
        for k, v in values.items():
            write(cfg / k, v + "\n")
        if not environment.is_file():
            registry = {"repos": {key: {"github": repo}},
                        "scopes": {"skiff-trial": {"repos": [key], "berths": [host], "issues": repo}}}
        write(cfg / "wharf/repos.json", json.dumps(registry) + "\n")
        # A file, never a link. Node-up retains its own narrowing and signed-in homes over this file.
        walk = cfg / "lighthouse/accounts.json"
        if not walk.exists():
            write(walk, json.dumps({"accounts": rows}) + "\n")
        grant(cfg, home, spec["granted_at"], environment.is_file())
    elif verb == "--hooks":
        wire_hooks(overlay, cfg, home, spec, tree)
    elif verb == "--schedule":
        return schedule(tree, cfg, home)
    elif verb == "--check":
        return subprocess.run([sys.executable, str(tree / "modules/regatta/bin/regatta"), "check"],
                              env=dict(os.environ, HOME=str(home), REGATTA_CONFIG=str(cfg), REGATTA_HOME=str(tree),
                                       CLAUDE_REPOS_JSON=str(cfg / "wharf/repos.json")),
                              stdin=subprocess.DEVNULL, timeout=300).returncode
    else:
        raise ValueError("expected --config, --hooks, --schedule or --check")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(render(sys.argv[1], Path(__file__).resolve().parent,
                        Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config/regatta"), Path.home()))
    except (OSError, ValueError, IndexError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit("shakedown overlay: " + str(error))
