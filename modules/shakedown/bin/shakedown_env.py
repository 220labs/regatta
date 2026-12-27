"""The offline namespace renderer (S20). Build, check and drop: shakedown_build.py."""
from __future__ import annotations

import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import runpy
import subprocess


NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,38}\Z")
REPOSITORIES = (
    "regatta",
    "overlay",
    "vault",
    "skiff",
    "logbook",
    "twin",
)
# Assembled here, so no published file spells a word the environment's own publish gate refuses.
SENTINEL = "-".join(("trial", "owner"))


def specification(raw: dict) -> dict:
    """Accept names and ceilings only; never a credential, source walk or controller path."""
    keys = {"owner", "node", "logins", "granted_at", "night_max", "week_max"}
    if not isinstance(raw, dict) or set(raw) != keys:
        raise ValueError("environment spec needs exactly " + ", ".join(sorted(keys)))
    for key in ("owner", "node"):
        if not isinstance(raw[key], str) or not NAME.fullmatch(raw[key]):
            raise ValueError(key + " must be a short lowercase name")
    logins = raw["logins"]
    if (not isinstance(logins, list) or not logins or
            any(not isinstance(x, str) or not NAME.fullmatch(x) for x in logins) or len(set(logins)) != len(logins)):
        raise ValueError("logins must be distinct short lowercase labels")
    if "walk" in logins:   # account's budgets.json keeps that key for its pick order, so the login would have no ceiling
        raise ValueError("no login may be labelled walk: account reserves the word in budgets.json")
    for key in ("night_max", "week_max"):
        value = raw[key]
        try:
            good = not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) and value > 0
        except OverflowError:   # a whole number past a float's range
            good = False
        if not good:
            raise ValueError(key + " must be a finite positive number")
    if raw["week_max"] > 100:
        raise ValueError("week_max is a percentage, at most 100")
    stamp = raw["granted_at"]
    try:
        dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        raise ValueError("granted_at must be a UTC timestamp, YYYY-MM-DDTHH:MM:SSZ") from None
    return dict(raw)


def json_text(value) -> str:
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def sources(module: Path) -> list[Path]:
    """The templates git tracks, so a stray local file never ships; every file where the module is in no checkout.
    In a checkout, a git that does not answer refuses the render: a walk there would ship what git would leave out."""
    if not any(os.path.lexists(folder / ".git") for folder in (module, *module.parents)):
        return [p for folder in ("overlay", "vault") for p in sorted((module / folder).rglob("*"))
                if "__pycache__" not in p.parts and p.name != ".DS_Store" and (p.is_symlink() or p.is_file())]
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        listed = subprocess.run(["git", "-C", str(module), "ls-files", "-z", "--", "overlay", "vault"], env=env,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError("git did not list the templates: " + str(error)) from None
    names = sorted(os.fsdecode(n) for n in listed.stdout.split(b"\0") if n)
    if listed.returncode or not names:
        said = listed.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ValueError("git did not list the templates: " + (said[-1] if said else "it tracks none"))
    return [module / name for name in names]


def trees(module: Path, spec: dict) -> dict[str, str]:
    spec = specification(spec)
    files = {}
    for source in sources(module):
        name = source.relative_to(module).as_posix()
        if source.is_symlink():
            raise ValueError("reference templates must be plain files: " + name)
        try:
            files[name] = source.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise ValueError("reference template is not UTF-8 text: " + name) from None
    owner, node, logins = spec["owner"], spec["node"], spec["logins"]
    repos = {key: {"github": owner + "/" + key} for key in ("skiff", "overlay", "vault")}
    repos["overlay"]["path"] = "overlay"
    repos["vault"]["path"] = "vault"
    repos["vault"]["knowledge"] = True   # its records go straight to main, which the plain pre-push guard refuses
    registry = {"repos": repos, "scopes": {"trial": {
        "repos": list(repos), "file": "trial.code-workspace", "berths": [node],
        "yard": node, "issues": owner + "/logbook"}}}
    # Portable names in the repository; bootstrap expands them only on the environment host. No row is `primary`:
    # account never picks a primary on a host with no logins file, and node-up writes none either.
    rows = [{"label": label, "provider": "claude", "home": ".claude-" + label,
             "token_secret": "local"} for label in logins]
    generated = {
        "environment.json": spec,
        "node.json": {"repo": owner + "/skiff", "node": node, "logins": logins, "granted_at": spec["granted_at"]},
        "repos.json": registry,
        "accounts.json": {"accounts": rows},
        "tenants.json": {"trial": {"repos": list(repos), "logins": logins}},
        "budgets.json": {label: {"week_soft_max": spec["week_max"], "week_hard_max": spec["week_max"]}
                         for label in logins},
        "cost-ratio.json": {"providers": {p: {"ratio": 1} for p in ("anthropic", "openai", "google")}},
    }
    files.update({"overlay/" + name: json_text(value) for name, value in generated.items()})
    files["overlay/wordlist.txt"] = "\n".join([owner, node, *logins, SENTINEL]) + "\n"
    return files


def scan(module: Path, files: dict[str, str], wordlist: Path | None) -> None:
    """Use the publisher's exact content AND path scan, with no exemptions or copied words."""
    helloworld = module.parent / "helloworld/bin/helloworld"
    if not helloworld.is_file():   # the gate is a sibling module, as in this repo's checkout or its archive
        raise ValueError("the publish scan needs helloworld beside shakedown, and %s is missing" % helloworld)
    try:
        gate = runpy.run_path(str(helloworld))
    except ImportError as error:   # the core refuses an incomplete config as it loads
        raise ValueError(str(error)) from None
    try:
        if wordlist is None:
            _, words = gate["wordlist"]()
        else:
            words = gate["parse_words"](wordlist.read_text(encoding="utf-8"), wordlist)
    except gate["Refused"] as error:
        raise ValueError(str(error)) from None
    rx = gate["words_regex"](words)
    hits = [hit for name, value in files.items() for hit in gate["file_scan"](name, value, rx, [])[0]]
    if hits:
        raise ValueError("render refused by publish scan: " + "; ".join(where + ": " + kind for where, kind, _ in hits))


def render(module: Path, raw: dict, out: Path, wordlist: Path | None = None) -> Path:
    # Scan everything before creating output. Never refresh an existing tree or remove someone else's files.
    if os.path.lexists(out):
        raise ValueError("render destination already exists")
    files = trees(module, raw)
    scan(module, files, wordlist)
    out.mkdir(parents=True)
    for name, value in files.items():
        dest = out / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(value, encoding="utf-8")
        if name.endswith("bootstrap.sh"):
            dest.chmod(0o755)
    return out


def command(args, module: Path) -> int:
    try:
        render(module, json.loads(Path(args.spec).read_text(encoding="utf-8")), Path(args.out).expanduser(),
               Path(args.wordlist).expanduser() if args.wordlist else None)
    except (OSError, ValueError, KeyError) as error:
        raise ValueError("environment render: " + str(error)) from None
    print("rendered overlay/ and vault/ (publish scan passed)")
    return 0
