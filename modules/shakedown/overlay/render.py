"""The node's allowlisted config and Claude hook wiring. No production values or secrets."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


GUARDS = ("/checkpoint.py", "/secrets_guard.py")


def write(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        path.unlink()
    path.write_text(value, encoding="utf-8")


def render(verb: str, overlay: Path, cfg: Path, home: Path) -> None:
    spec = json.loads((overlay / "node.json").read_text())
    tree = home / "projects/regatta"
    repo, host = spec["repo"], spec["node"]
    key = repo.split("/")[-1]
    rows = [{"label": label, "provider": "claude", "home": "~/.claude-" + label,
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
        }
        # Declared module keys must exist under an overlay. Empty values grant no peer, vault, page or runner.
        for k in ("lighthouse/vault", "wharf-runs/orca-pairs", "wharf-runs/ssh", "wharf-runs/dispatch-host",
                  "wharf-runs/public-repos", "wharf-runs/load-max", "wharf-runs/load-margin", "wharf/ci-runner-ssh",
                  "wharf/ci-runner-labels", "helm/people", "helm/talk-url", "helm/talk-hosts"):
            values[k] = ""
        for k, v in values.items():
            write(cfg / k, v + "\n")
        registry = {"repos": {key: {"github": repo}},
                    "scopes": {"skiff-trial": {"repos": [key], "berths": [host], "issues": repo}}}
        write(cfg / "wharf/repos.json", json.dumps(registry) + "\n")
        # A file, never a link. Node-up retains its own narrowing and signed-in homes over this file.
        walk = cfg / "lighthouse/accounts.json"
        if not walk.exists():
            write(walk, json.dumps({"accounts": rows}) + "\n")
        write(home / ".local/state/autofinish/landings",
              json.dumps({"by": "shakedown", "ts": spec["granted_at"]}) + "\n")
    elif verb == "--hooks":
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
        for row in walk["accounts"]:
            if row.get("provider", "claude") == "claude":
                path = row.get("home", "")
                if path.startswith("~/"):
                    dirs.add(home / path[2:])
        for folder in dirs:
            settings = folder / "settings.json"
            data = json.loads(settings.read_text()) if settings.exists() else {}
            data["hooks"] = hooks
            data["env"] = {**data.get("env", {}), "CLAUDE_CODE_SESSIONEND_HOOKS_TIMEOUT_MS": "30000"}
            write(settings, json.dumps(data, indent=2) + "\n")
    else:
        raise ValueError("expected --config or --hooks")


if __name__ == "__main__":
    render(sys.argv[1], Path(__file__).resolve().parent,
           Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config/regatta"), Path.home())
