"""`env build`, `env check`, `env drop`: a ledger over a GitHub organization of the environment's own (test-env S21).

The ledger, `<state>/env/ledger.json`, is the only list of what the environment made: a build resumes from it and a
drop reads nothing else. A repository is written there before GitHub is asked for it, so a build cut between the two
finds its own again and never takes over another's. Its hosts are shakedown_hosts.py's; pages and jobs join in S25 and S26.
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import datetime as dt
import fcntl
import functools
import json
import netrc
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Iterator

import shakedown_env as E
import shakedown_hosts as H
import shakedown_node as N
import shakedown_runner as R
from shakedown_hosts import Owed, Red

NIGHT_MAX, WEEK_MAX = 30.0, 10.0   # until S24 sets shakedown/env-max from a measured run
PUSH_TIMEOUT_S = 2400
CLOCK_SKEW_S = 600
DELETE_SETTLE_S = (0, 1, 3)   # the waits before each read that asks whether a deleted repository is gone
PLACE = re.compile(r"[\w./-]+\.[A-Za-z]{1,8}|[\w./-]+:[A-Za-z_]\w*", re.A)
# github-repo's own advice: that tool works on the caller's registry, production's here, so it is cut from a relayed note
ADVICE = re.compile(r"\s*[—,;]?\s*(?:then )?\S*bin/repos --github --apply.*$")
GONE_OR_UNREAD = "reads 404: deleted, or the token no longer reads the organization"
# config key, default place in the controller's vault, the owner's once-step it belongs to
CREDENTIALS = (("env-token-secret", "shakedown-env.env:GH_TOKEN", 2),
               ("env-space-secret", "shakedown-env.env:SPACESHEEP_KEY", 3),
               ("env-project-secret", "shakedown-env.env:PROJECT_KEY", 4))
READMES = {"logbook": "# Logbook\n\nThe environment's own bugs, and its queue's home.\n",
           "twin": "# Twin\n\nWhere the environment's own nightly publishes.\n"}
IDENTITY = "the machine identity"
# The surface map's rows a namespace alone proves (environment G13), each by what the organization's repository holds.
TWINS = {
    "the overlay: installer; registry; settings; rules": (
        "overlay", ("bootstrap.sh", "render.py", "values.json", "rules/environment.md")),
    "the vault: the owner's profile; bulletin; memory; dreams; ideas; log; reports": (
        "vault", ("me/profile.md", "dreams/.gitkeep", "ideas/.gitkeep")),
    "the registry of repositories and scopes": ("overlay", ("repos.json",)),
    "the login walk": ("overlay", ("accounts.json",)),
    "tenants and week budgets": ("overlay", ("tenants.json", "budgets.json")),
    "the publish gate's private word list": ("overlay", ("wordlist.txt",)),
    "the bulletin; memory; the weekly log": ("vault", ("bulletin.md", "memory/.gitkeep", "log.md")),
    "usage data and the cost ratio": ("overlay", ("cost-ratio.json",)),
}


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Forge:
    """`gh` under one credential: the organization's token, or the controller's own where none is given."""

    def __init__(self, token: str | None = None) -> None:
        self.env = dict(R._git_env(), GH_PROMPT_DISABLED="1")
        if token is not None:
            for key in ("GH_HOST", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "GITHUB_TOKEN", "GIT_SSH",
                        "GIT_SSH_COMMAND"):   # its git goes by https alone (Build.road)
                self.env.pop(key, None)
            self.env.update({"GH_TOKEN": token, "GIT_CONFIG_COUNT": "3", "GIT_CONFIG_KEY_0": "credential.helper",
                             "GIT_CONFIG_VALUE_0": "", "GIT_CONFIG_KEY_1": "credential.helper",
                             "GIT_CONFIG_VALUE_1": "!gh auth git-credential",
                             # github-repo's push too: a login's own hooks would run with this token, and may refuse it
                             "GIT_CONFIG_KEY_2": "core.hooksPath", "GIT_CONFIG_VALUE_2": os.devnull})

    def api(self, path: str, method: str = "GET") -> tuple[int, Any]:
        """(200, the answer) or (a refusal's status, None). No answer, a 5xx or a rate limit is Transport."""
        try:
            r = subprocess.run(["gh", "api", path, "--method", method], env=self.env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        except (OSError, subprocess.SubprocessError) as e:
            raise R.Transport("GitHub: %s %s did not answer (%s)" % (method, path, type(e).__name__)) from None
        if r.returncode == 0:
            try:
                return 200, json.loads(r.stdout) if r.stdout.strip() else None
            except ValueError:
                raise R.Transport("GitHub: %s %s answered no JSON" % (method, path)) from None
        said = (r.stderr.strip().splitlines() or ["exit %d" % r.returncode])[-1]
        status = re.search(r"\(HTTP (\d{3})\)", r.stderr)
        code = int(status.group(1)) if status else 0
        if not 400 <= code < 500 or code == 429 or "rate limit" in r.stderr.lower():
            raise R.Transport("GitHub: %s %s: %s" % (method, path, said))
        return code, None

    def repo(self, slug: str) -> dict[str, Any] | None:
        code, got = self.api("repos/" + slug)
        if code == 200 and isinstance(got, dict):
            return got
        if code == 404:
            return None
        raise Owed("the credential reads HTTP %d on %s" % (code, slug))

    def head(self, slug: str) -> str | None:
        """main's commit; None for an empty repository (409), "" for one that holds commits and no main (404)."""
        code, got = self.api("repos/" + slug + "/git/ref/heads/main")
        if code in (404, 409):
            return None if code == 409 else ""
        if code != 200:
            raise Owed("the credential reads HTTP %d on %s's main" % (code, slug))
        return got["object"]["sha"]


class Ledger:
    def __init__(self, state: Path) -> None:
        self.state, self.base = state, state / "env"
        self.path = self.base / "ledger.json"
        self.data: dict[str, Any] = {}
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8"))
                if self.data["version"] != 1 or not isinstance(self.data["repos"], dict):
                    raise ValueError("not a version 1 ledger")
            except (OSError, ValueError, KeyError, TypeError) as e:
                raise ValueError("%s does not read (%s); nothing touched" % (self.path, e)) from None

    def save(self) -> None:
        self.base.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.base, prefix=".ledger-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(E.json_text(self.data))
        os.replace(tmp, self.path)

    def phase(self, name: str, word: str, why: str, seconds: float) -> None:
        self.data["phases"][name] = dict(state=word, why=why, at=now(), seconds=round(seconds, 1))
        self.save()


@contextlib.contextmanager
def locked(state: Path) -> Iterator[None]:
    state.mkdir(parents=True, exist_ok=True)
    with open(state / "env.lock", "a") as f:   # beside the folder a drop removes, never unlinked
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("another env build, env drop or run --target env is running under " + str(state)) from None
        yield


# ---------------------------------------------------------------- the owner's once, and the plan


def kept_at(key: str, spec: str) -> str:
    """SPEC, a place in the vault: `<file>:<KEY>`, or a file name with its suffix. Anything else may be the credential
    itself, so it is refused unquoted, before a ledger could copy it."""
    if not PLACE.fullmatch(spec) or re.search(r"gh[a-z]_|github_pat_", spec):
        raise Owed("shakedown/%s holds no place in the vault (`<file>:<KEY>`, or a file name with its suffix); its value "
                   "is not shown, as it may be a credential" % key)
    return spec


def secret(cli: Any, key: str, spec: str) -> str:
    kept_at(key, spec)
    try:
        return N.delivery_tool(cli.module_root().parents[1]).resolve_secret(key, spec)[0]
    except N.CONTROLLER_ERRORS as e:
        said = str(e)
        if spec not in [default for _, default, _ in CREDENTIALS]:   # typed, so its words may be the credential's
            for words, name in ((spec, "<its place>"), (spec.partition(":")[2], "<its KEY>")):
                said = said.replace(words, name) if words else said
        raise Owed("shakedown/%s: %s" % (key, said)) from None


def once(cli: Any, hosts: int) -> list[tuple[str, str]]:
    """(a word, what is missing) a hand step, from the controller's config and vault; no network. `later`: only a host
    needs it; `host`: only a host can say, so it is never counted as owed here."""
    keys = {k: bool(cli.read_config_key(k)) for k in ("env-org", "env-project", "env-controller", "env-space", "logins")}
    out = {1: "" if keys["env-org"] else "shakedown/env-org is unset"}
    for key, default, n in CREDENTIALS:
        try:
            secret(cli, key, cli.read_config_key(key) or default)
            out[n] = ""
        except Owed as e:
            out[n] = str(e)
    needed = keys if hosts else ("env-org", "logins")
    out[5] = ", ".join("shakedown/" + k for k in needed if not keys[k])
    out[6] = "`env check` asks each host for it (builder-host check)" if hosts else "read on the hosts, never from here"
    later = {6: "host"} if hosts else {3: "later", 4: "later", 6: "later"}
    return [(later.get(n, "owed") if out[n] else "ok", out[n]) for n in sorted(out)]


def once_lines(steps: list[dict[str, str]], state: list[tuple[str, str]]) -> list[str]:
    lines = ["the owner's, once (%d):" % len(steps)]
    for i, (step, (word, why)) in enumerate(zip(steps, state), 1):
        lines += ["  %-5s %d  %s" % (word, i, step["what"]), "           where: %s" % step["where"]]
        if why:
            lines.append("           %s: %s" % (dict(owed="missing", host="read there").get(word, "a host needs it"), why))
    return lines


def manifest(cli: Any) -> dict[str, Any]:
    return json.loads((cli.module_root() / "settings/env-manifest.json").read_text(encoding="utf-8"))


def bill(m: dict[str, Any], hosts: int, minutes: int, machine: str) -> list[str]:
    if not hosts:
        return ["", "the bill (real money, list)", "  the namespace: no host                        0.00 USD"]
    if machine != m["hosts"]["env-machine"]:
        return ["", "the bill (real money, list)", "  not known: a price is kept for %s alone, and shakedown/env-machine is %s" %
                (m["hosts"]["env-machine"], machine)]
    p, hour = m["prices"], m["prices"]["host_usd_hour"]
    smokes = minutes + m["run_minutes"]["smokes"]
    roads = smokes + m["run_minutes"]["three_roads_side_by_side"]
    rows = (("a host-hour", hour), ("build and smokes, one host", smokes / 60 * hour),
            ("a build, three roads and a drop", hosts * roads / 60 * hour), ("a day standing", hosts * 24 * hour))
    return ["", "the bill (real money, list; %s)" % p["host_source"]] + ["  %-45s %.2f USD" % r for r in rows]


def plan(cli: Any, hosts: int) -> str:
    m = manifest(cli)
    phases = [p for p in m["phases"] if hosts or p["n"] in m["phases_without_a_host"]]
    minutes = sum(p["minutes"] for p in phases)
    lines = ["shakedown env build --dry-run   (%d host%s)" % (hosts, "" if hosts == 1 else "s"), ""]
    lines += once_lines(m["once"], once(cli, hosts)) + ["", "the ledger:"]
    for p in phases:
        lines += ["  would  %d %-9s %s" % (p["n"], p["name"], p["does"]), "            by: %s" % p["verb"],
                  "            exists: %s · hands: %s · about %d min" % (p["exists"], p["hands"], p["minutes"])]
    lines += ["", "phases: %d; minutes to a verdict, planned: %d" % (len(phases), minutes),
              "", "shakedown env drop:"] + ["  " + d for d in m["drop"]]
    return "\n".join(lines + bill(m, hosts, minutes, cli.read_config_key("env-machine") or m["hosts"]["env-machine"])) + "\n"


# ---------------------------------------------------------------- the fence


def production(cli: Any) -> tuple[dict[str, str], dict[str, str]]:
    """The controller's own repositories, by what names each: the fence's far side. Then what names one this cannot
    read (an ssh alias, a folder), with why: never dropped in silence, since the fence did not ask about it."""
    found, unread = {}, {}
    for key in ("wharf-runs/queue-repo", "helm/logbook-repo"):
        try:
            value = cli._read_optional_config_file(key)
        except cli.Refused as e:
            unread[key] = str(e)
            continue
        if value:
            found[key] = value
    try:
        r = subprocess.run(["git", "-C", str(cli.module_root()), "config", "--get", "remote.origin.url"], env=R._git_env(),
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=R.GIT_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as e:
        unread["this checkout's origin"] = "git config: " + type(e).__name__
    else:
        if r.returncode == 0:
            found["this checkout's origin"] = r.stdout.strip()
        elif r.returncode != 1:   # 1: no origin is set
            unread["this checkout's origin"] = "git config exits %d" % r.returncode
    out = {}
    for where, value in found.items():
        m = re.search(r"(?:^|github\.com(?::\d+)?[:/])([A-Za-z0-9-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?$", value)
        if m:
            out[m.group(1)] = where
        else:
            unread[where] = "its address is not one of github.com's"
    return out, unread


def registry(cli: Any) -> Any:
    path = cli.config_dir() / "wharf/repos.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise R.Blocked("production's registry does not read: %s" % e) from None


def apart(cli: Any, org: str) -> None:
    """Refuse an organization production already names: every write and delete below lands in it."""
    slugs, unread = production(cli)
    for where, why in unread.items():
        raise ValueError("production's %s does not say which repository it is (%s), so nothing shows it is another "
                         "owner's; no repository touched" % (where, why))
    if any(slug.lower().startswith(org + "/") for slug in slugs) or naming(registry(cli), org):
        raise ValueError("shakedown/env-org names an owner production uses; the environment needs one of its own")


def naming(value: Any, org: str, *nodes: str) -> list[str]:
    """The strings in VALUE, keys included, that name a repository of ORG or one of the hosts NODES: bare, under a domain,
    as its guest's row (`<host>-agent`) or as one of that row's builders (`-<vendor>`). Another host's `<node>-2` is no hit."""
    host = r"|(?:%s)(?:-agent)?(?:-(?:claude|cc|codex|gpt|antigravity|agy))?(?![\w-])" % "|".join(
        map(re.escape, nodes)) if nodes else ""
    rx = re.compile(r"(?<![\w.-])(?:%s/%s)" % (re.escape(org), host), re.I)
    found, left = set(), [value]
    while left:
        v = left.pop()
        if isinstance(v, dict):
            left += [*v, *v.values()]
        elif isinstance(v, list):
            left += v
        elif isinstance(v, str) and rx.search(v):
            found.add(v)
    return sorted(found)


class Verdict:
    """Rows of ground truth; a row that cannot be read is blocked, never red and never green."""

    def __init__(self, cli: Any) -> None:
        self.rows: list[dict[str, str]] = []
        self.unread = (R.Transport, R.Blocked, Owed, cli.Refused, RuntimeError, OSError)

    @contextlib.contextmanager
    def group(self, group: str, what: str) -> Iterator[Any]:
        def row(ok: bool, got: str = "") -> None:
            self.rows.append(dict(group=group, what=what, verdict="green" if ok else "red", got=got))
        try:
            yield row
        except self.unread as e:
            self.rows.append(dict(group=group, what=what, verdict="blocked", got=str(e)))

    def text(self) -> str:
        words = {"green": "ok", "red": "FAIL", "blocked": "blocked", "owed": "owed"}
        lines = ["  %-8s%-11s%s%s" % (words[r["verdict"]], r["group"], r["what"], ": " + r["got"] if r["got"] else "")
                 for r in self.rows]
        twins = [r["verdict"] for r in self.rows if r["group"] == "twin"]
        return "\n".join(lines + ["  twins proven: %d of the %d it should hold by now" % (twins.count("green"), len(twins))])

    def settle(self) -> str:
        for word, error in (("red", Red), ("blocked", R.Blocked)):
            bad = [r for r in self.rows if r["verdict"] == word]
            if bad:
                raise error("%d %s, first: %s %s" % (len(bad), word, bad[0]["what"], bad[0]["got"]))
        owed = sum(r["verdict"] == "owed" for r in self.rows)
        return "%d rows green%s" % (len(self.rows) - owed, ", %d owed" % owed if owed else "")


def token_refused(v: Verdict, cli: Any, forge: Forge) -> None:
    """Each private production repository reads under the controller's credential and not under the organization's
    token. A public one gets no row: any credential reads it, so there is nothing to refuse."""
    slugs, unread = production(cli)
    asked = len(unread)
    for where, why in unread.items():
        with v.group("fence", "the token is refused on production's " + where):
            raise R.Blocked("%s: that repository was not asked about" % why)
    for slug, where in slugs.items():
        with v.group("fence", "the token is refused on production's " + where) as row:
            asked += 1
            found = Forge().repo(slug)
            if not found:
                raise R.Blocked("the controller's own credential reads no repository there, so a refusal proves nothing")
            if not found["private"]:
                asked -= 1
                continue
            code, _ = forge.api("repos/" + slug)
            if code not in (200, 403, 404):
                raise R.Blocked("HTTP %d" % code)
            row(code != 200, "it reads it" if code == 200 else "HTTP %d" % code)
    if not asked:
        with v.group("fence", "the token is refused on a production repository"):
            raise R.Blocked("no config key and no origin names a private one, so nothing was proven")


def production_silent(v: Verdict, cli: Any, org: str, nodes: list[str]) -> None:
    """Production's registry, queue and host lists name nothing of the environment's."""
    with v.group("fence", "production's registry names nothing of it") as row:
        hits = naming(registry(cli), org, *nodes)
        row(not hits, ", ".join(hits))
    with v.group("fence", "production's queue names nothing of it") as row:
        home = cli._read_optional_config_file("wharf-runs/queue-repo")
        if not home:
            raise R.Blocked("wharf-runs/queue-repo is unset")
        entries, _ = R._fetch_queue_snapshot(home, include_logs=False)
        hits = naming(entries, org, *nodes)
        row(not hits, ", ".join(hits) or "%d entries" % len(entries))
    with v.group("fence", "production's host lists name nothing of it") as row:
        hits, read = [], []
        for key in ("regatta/fleet-ssh", "lighthouse/hosts", "wharf/hosts"):
            text = cli._read_config_path(cli.config_dir() / key, keep_lines=True)
            if text:
                read.append(key)
                hits += [key + ": " + x for x in naming(text.splitlines(), org, *nodes)]
        if not read:
            raise R.Blocked("no host list is set, so nothing was read")
        row(not hits, ", ".join(hits) or "read " + ", ".join(read))


# ---------------------------------------------------------------- the environment


class Environment:
    """One organization, reached with its own token alone, and the ledger of what was made there."""

    def __init__(self, cli: Any, ledger: Ledger) -> None:
        self.cli, self.ledger = cli, ledger
        self.org: str = ledger.data["org"]

    @functools.cached_property
    def hosts_made(self) -> H.Hosts:
        return H.Hosts(self.cli, self.ledger, self.credential)

    def credential(self, key: str) -> str:
        """Today's key says where a credential is kept, since one may move after the build; its default place stands in,
        and for the organization's token the place the ledger was made with."""
        default = {k: d for k, d, _ in CREDENTIALS}[key]
        if key == CREDENTIALS[0][0]:
            default = self.ledger.data["token_secret"]
        return secret(self.cli, key, self.cli.read_config_key(key) or default)

    def sign_in(self) -> str:
        """The organization's token out of the vault, its login read back. No other credential is used on its side."""
        self.forge = Forge(self.credential(CREDENTIALS[0][0]))
        code, me = self.forge.api("user")
        if code != 200:
            raise Owed("step 2: the organization's token reads HTTP %d on its own login" % code)
        return me["login"]

    def ours(self, row: dict[str, Any], found: dict[str, Any], head: str | None) -> bool:
        """FOUND is what ROW made: its id, or, where a cut build kept none, its commit or an empty repository as young."""
        if found["full_name"].lower() != (self.org + "/" + row["name"]).lower():   # GitHub follows a rename
            return False
        if "id" in row:
            return found["id"] == row["id"]
        if "since" not in row:
            return False
        if head is not None:
            return head == row.get("head")
        made = dt.datetime.strptime(found["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        return -CLOCK_SKEW_S <= made.timestamp() - row["since"] <= PUSH_TIMEOUT_S + CLOCK_SKEW_S

    # ------------------------------------------------ the verdict

    def rows(self) -> Verdict:
        v, data = Verdict(self.cli), self.ledger.data
        repos: dict[str, dict[str, Any]] = {}
        read: dict[str, dict[str, Any] | None] = {}
        silent: dict[str, Exception] = {}
        for name in E.REPOSITORIES:
            try:
                read[name] = self.forge.repo(self.org + "/" + name)
            except v.unread as e:
                silent[name] = e
        # One missing among others that read is absent. Where none the ledger made reads, the token may be what is gone.
        made_ones = [n for n in E.REPOSITORIES if "id" in data["repos"].get(n, {})]
        lost = bool(made_ones) and not any(read.get(n) for n in made_ones)
        unread = {n for n in E.REPOSITORIES if n in silent or lost and not read[n]}
        for name in E.REPOSITORIES:
            with v.group("repository", self.org + "/" + name) as row:
                if name in unread:
                    raise silent.get(name) or R.Blocked(GONE_OR_UNREAD)
                made, found = data["repos"].get(name, {}), read[name]
                good = bool(found and "id" in made and self.ours(made, found, None))
                if good:
                    repos[name] = found
                row(good and found["private"], "" if good and found["private"] else "absent" if not found
                    else "public" if good else "not the one the ledger made")
        self.twins(v, repos, unread)
        if self.hosts_made.standing():
            self.hosts_made.verdict(v)
        token_refused(v, self.cli, self.forge)
        production_silent(v, self.cli, self.org, sorted({H.first(data), *H.rows_of(data)}))
        return v

    def twins(self, v: Verdict, repos: dict[str, dict[str, Any]], unread: set[str]) -> None:
        """The surface map's rows. One that rests on a repository in UNREAD is blocked, as that repository's own is."""
        def needs(name: str) -> None:
            if name in unread:
                raise R.Blocked(name + " did not read")

        trees: dict[str, set[str]] = {}
        for name in ("overlay", "vault"):
            if name in repos:
                with contextlib.suppress(R.Transport):   # its rows below say blocked
                    code, got = self.forge.api("repos/%s/%s/git/trees/main?recursive=1" % (self.org, name))
                    if code in (404, 409):
                        trees[name] = set()
                    elif code == 200 and not got.get("truncated"):
                        trees[name] = {x["path"] for x in got["tree"] if x["type"] == "blob"}
        for surface, (name, paths) in TWINS.items():
            with v.group("twin", surface) as row:
                needs(name)
                if name in repos and name not in trees:
                    raise R.Blocked("%s's tree did not read" % name)
                absent = [p for p in paths if p not in trees.get(name, ())]
                if name == "overlay" and paths == ("repos.json",) and not absent:
                    row(*self.registry_twin())
                else:
                    row(not absent, "absent: " + ", ".join(absent) if absent else "")
        with v.group("twin", "the tree") as row:
            needs("regatta")
            code, _ = self.forge.api("repos/%s/regatta/commits/%s" % (self.org, self.ledger.data["commit"]))
            if code not in (200, 404, 409, 422):
                raise R.Blocked("HTTP %d" % code)
            row("regatta" in repos and code == 200, self.ledger.data["commit"][:9])
        logbook = repos.get("logbook", {})
        with v.group("twin", "the queue's home: three refs") as row:
            needs("logbook")
            row(bool(logbook.get("permissions", {}).get("push")), "" if logbook else "no logbook")
        with v.group("twin", "the logbook: bugs; stalls; alarms; held nights") as row:
            needs("logbook")
            row(bool(logbook.get("has_issues")), "" if logbook else "no logbook")
        with v.group("twin", IDENTITY) as row:
            code, me = self.forge.api("user")
            if code != 200:
                raise R.Blocked("HTTP %d" % code)
            login = self.ledger.data.get("login")
            if not login:
                raise R.Blocked("no build has passed preflight yet, so the ledger names no login")
            if not repos:
                raise R.Blocked("no repository the ledger made reads")
            bare = [n for n, found in repos.items() if not found.get("permissions", {}).get("admin")]
            if me["login"] == login and not bare:
                for name in E.REPOSITORIES:   # what did read is sound; the row still rests on all six
                    needs(name)
            row(me["login"] == login and not bare, "holds no Administration on " + ", ".join(bare) if bare
                else "" if me["login"] == login else "the token is another login's")

    def registry_twin(self) -> tuple[bool, str]:
        code, got = self.forge.api("repos/%s/overlay/contents/repos.json" % self.org)
        if code != 200:
            raise R.Blocked("repos.json reads HTTP %d" % code)
        try:
            slugs = [str(r.get("github")) for r in json.loads(base64.b64decode(got["content"]))["repos"].values()]
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):   # the environment's drift, so red
            return False, "repos.json does not read"
        away = [s for s in slugs if not s.lower().startswith(self.org + "/")]
        return bool(slugs) and not away, "names " + ", ".join(away) if away else ""


class Build(Environment):
    def __init__(self, cli: Any, ledger: Ledger, wordlist: Path | None, count: int = 0) -> None:
        super().__init__(cli, ledger)
        self.wordlist, self.folders, self.count = wordlist, ledger.base / "repos", count

    def preflight(self) -> tuple[str, str]:
        login = self.sign_in()
        code, org = self.forge.api("orgs/" + self.org)
        if code != 200 or org["login"].lower() != self.org:
            raise Owed("step 1: no organization of that name reads (HTTP %d)" % code)
        fence = Verdict(self.cli)
        token_refused(fence, self.cli, self.forge)
        fence.settle()   # before anything is made with a token that reaches further than it should
        if self.count:
            self.hosts_made.ready()
        elif self.hosts_made.standing():   # asked for none: `hosts` lets go of what was never brought up, and needs no more
            self.hosts_made.activate()
        self.ledger.data["login"] = login
        return "ok", "the token signs in, the organization exists, and no private production repository reads"

    def namespace(self) -> tuple[str, str]:
        rows = self.ledger.data["repos"]
        if any(rows.get(name, {}).get("state") != "made" for name in ("overlay", "vault")):
            rows.setdefault("regatta", dict(name="regatta"))
            self.rendered()   # its publish scan may refuse, so before the first repository is made
        made = [name for name in E.REPOSITORIES if self.place(name)]
        return ("made", ", ".join(made)) if made else ("ok", "six repositories stand")

    def hosts(self) -> tuple[str, str]:
        return self.hosts_made.hosts(self.count)

    def up(self) -> tuple[str, str]:
        return self.hosts_made.up()

    def logins(self) -> tuple[str, str]:
        return self.hosts_made.logins()

    def verdict(self) -> tuple[str, str]:
        v = self.rows()
        print(v.text())
        return "ok", v.settle()

    def run(self) -> int:
        over_hosts = ((2, "hosts"), (3, "up"), (4, "logins")) if self.count else (
            (2, "hosts"),) if self.hosts_made.standing() else ()
        for n, name in ((0, "preflight"), (1, "namespace"), *over_hosts, (7, "verdict")):
            began = time.monotonic()
            try:
                (word, why), code = getattr(self, name)(), 0
            except (Owed, Red, R.Transport, R.Blocked, OSError, subprocess.SubprocessError) as e:
                word, why, code = "owed" if isinstance(e, Owed) else "FAIL", str(e), 1 if isinstance(e, Red) else 3
            self.ledger.phase(name, word, why, time.monotonic() - began)
            print("  %-5s %d %-9s %s" % (word, n, name, why), flush=True)
            if code:
                print("run env build --hosts %d again to resume; the ledger: %s" % (self.count, self.ledger.path))
                return code
        return 0

    # ------------------------------------------------ one repository

    def place(self, name: str) -> bool:
        """Make NAME unless the ledger has; True where this pass made it."""
        slug, row = self.org + "/" + name, self.ledger.data["repos"].setdefault(name, dict(name=name))
        found = self.forge.repo(slug)
        if row.get("state") == "made":
            if not found:
                raise R.Blocked("%s %s; renew the token, or `env drop`, then build" % (slug, GONE_OR_UNREAD))
            if not self.ours(row, found, None):
                raise Red("%s is not the repository the ledger made; `env drop`, then build" % slug)
            return False
        self.seed(name, row)
        on_main = self.forge.head(slug) if found else None
        if found and not self.ours(row, found, on_main):
            raise Red("%s exists and this ledger did not make it; nothing touched" % slug)
        if on_main != row["head"]:
            self.road(name)
        if not found:
            for stale in ("id", "settled"):   # a dropped one's
                row.pop(stale, None)
            row.update(state="making", since=int(time.time()))
            self.ledger.save()
        if on_main != row["head"]:
            self.create(name, row)
            row["settled"] = True
        elif not row.get("settled"):   # pushed by a pass cut before github-repo's last steps, which it never repeats
            row["notes"] = ["the pass that pushed it was cut before github-repo finished, so its hold label, main's "
                            "protection and merge settings may be unset; set them by hand, or `env drop` and build again"]
        for note in row.get("notes", ()):
            print("  ⚠ %s: %s" % (slug, note))
        found = self.forge.repo(slug)
        if not found or self.forge.head(slug) != row["head"]:
            raise Red("%s does not read back as pushed" % slug)
        row.update(state="made", id=found["id"], at=now())
        self.ledger.save()
        return True

    def road(self, name: str) -> None:
        """Refuse a push git would send by another road than the organization's token: a login's insteadOf or pushInsteadOf
        (an ssh address goes out under that login's own key), its http.extraHeader, or its .netrc, which git's transport
        reads before any helper. Each may hold a credential, so none is quoted. The address is asked of a remote as
        github-repo adds it, since `ls-remote --get-url` answers for the fetch alone."""
        folder, url = self.folders / name, "https://github.com/%s/%s.git" % (self.org, name)
        if self.git(folder, "remote"):   # a cut pass left its origin, which github-repo reads as adopted
            self.git(folder, "remote", "remove", "origin")
        self.git(folder, "remote", "add", "origin", url)
        try:
            for way in ((), ("--push",)):
                goes = self.git(folder, "remote", "get-url", *way, "origin")
                if goes != url and not goes.startswith("file://"):   # a folder takes no credential (the suite's GitHub)
                    raise Owed("this login's git config rewrites %s, past the organization's token; take its url.*.insteadOf "
                               "or pushInsteadOf rule out for the build" % url)
        finally:
            self.git(folder, "remote", "remove", "origin")
        header = subprocess.run(["git", "config", "--get-urlmatch", "http.extraheader", url], cwd=folder, env=self.forge.env,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=R.GIT_TIMEOUT_S)
        if header.returncode != 1:   # 1: none is set
            raise Owed("this login's git config may send an http.extraHeader of its own to %s, past the organization's token; "
                       "take it out for the build" % url)
        try:
            held = netrc.netrc(os.path.join(self.forge.env.get("HOME") or os.path.expanduser("~"), ".netrc"))
            own = held.authenticators("github.com") is not None
        except FileNotFoundError:
            own = False
        except (OSError, netrc.NetrcParseError, UnicodeError):   # git may read what this cannot
            own = True
        if own:
            raise Owed("this login's .netrc answers for github.com (or does not read), past the organization's token; take "
                       "that entry out for the build")

    def create(self, name: str, row: dict[str, Any]) -> None:
        """wharf's `github-repo --owner`, the fleet's one road to a new repository, under a config dir of the
        environment's own: its registry names the token's login alone, and no folder here is one it registers."""
        identity = self.ledger.base / "config/identity/repos.json"
        projects = self.ledger.base / "config/regatta/projects"
        for path, text in ((identity, E.json_text({"repos": {"identity": {
                "github": self.ledger.data["login"] + "/identity"}}})), (projects, str(self.ledger.base / "projects") + "\n")):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        tool = os.environ.get("SHAKEDOWN_GITHUB_REPO") or str(self.cli.module_root().parent / "wharf/bin/github-repo")
        env = dict(self.forge.env, REGATTA_CONFIG=str(self.ledger.base / "config"), CLAUDE_REPOS_JSON=str(identity),
                   REGATTA_GH_ETAG="0")
        folder = self.folders / name
        try:
            r = subprocess.run([sys.executable, tool, str(folder), "--owner", self.org], env=env, cwd=folder,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=PUSH_TIMEOUT_S)
        except (OSError, subprocess.SubprocessError) as e:
            raise R.Transport("github-repo did not finish on %s (%s)" % (name, type(e).__name__)) from None
        said = [ln for ln in (r.stdout + r.stderr).splitlines() if ln.strip()]
        # a free organization protects no private main: said, not failed
        row["notes"] = [ADVICE.sub("", ln.partition("⚠")[2]).strip() for ln in said if "⚠" in ln]
        if r.returncode:
            self.refused(name, row, said or ["exit %d" % r.returncode])

    def refused(self, name: str, row: dict[str, Any], said: list[str]) -> None:
        """github-repo's own words, as this tool's: silence and a failed push resume (3), a 401 or 403 is a hand step."""
        whole = "\n".join(said)
        create = re.search(r"refused to create .*?\(HTTP (\d+)", whole)
        code = int(create.group(1)) if create else None
        why = "github-repo refused %s: %s" % (name, said[-1])
        silent = "but the push failed" in whole or "GitHub token is missing, not" in whole   # its /user went unanswered
        if code in (0, 429) or code and (code >= 500 or "rate limit" in whole.lower()) or silent:
            raise R.Transport(why)
        if code and code != 422:   # nothing was made, so an empty one found later is not ours; 422 may say it exists
            for word in ("state", "since"):
                row.pop(word, None)
            self.ledger.save()
        raise (Owed if code in (401, 403) else Red)(why)

    def git(self, cwd: Path, *args: str, stdin: Any = subprocess.DEVNULL) -> str:  # cq: git-wrapper fixed dates, one token, a failure is the phase's Red
        stamp = self.ledger.data["started"]
        env = dict(self.forge.env, GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)   # a lost folder re-makes its commit
        r = subprocess.run(["git", "-c", "user.name=Shakedown", "-c", "user.email=shakedown.invalid",
                            "-c", "commit.gpgsign=false", "-c", "core.hooksPath=" + os.devnull, *args], cwd=cwd, env=env, stdin=stdin, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=PUSH_TIMEOUT_S)
        if r.returncode:
            raise Red("git %s: %s" % (args[0], (r.stderr.strip().splitlines() or ["exit %d" % r.returncode])[-1]))
        return r.stdout.strip()

    def seed(self, name: str, row: dict[str, Any]) -> None:
        """NAME's local repository with the main to push, whole or not there: made aside, then renamed."""
        folder, aside = self.folders / name, self.folders / ("." + name)
        if row.get("head") and folder.is_dir():
            return
        for old in (folder, aside):
            shutil.rmtree(old, ignore_errors=True)
        aside.mkdir(parents=True)
        if name == "regatta":
            self.mirror(aside)
        else:
            self.fill(name, aside)
            self.git(aside, "init", "-q", "-b", "main", "--template=")
            self.git(aside, "add", "-A", "-f")
            self.git(aside, "commit", "-q", "-m", "shakedown: the environment's " + name)
        (aside / ".git/hooks").mkdir(exist_ok=True)   # github-repo puts the push guard there
        os.replace(aside, folder)
        row["head"] = self.git(folder, "rev-parse", "main")
        self.ledger.save()

    def fill(self, name: str, folder: Path) -> None:
        if name in READMES:
            (folder / "README.md").write_text(READMES[name], encoding="utf-8")
        elif name == "skiff":
            self.seed("regatta", self.ledger.data["repos"]["regatta"])   # at once while its folder stands
            N.skiff_tree(self.folders / "regatta", folder)
        else:
            shutil.copytree(self.rendered() / name, folder, dirs_exist_ok=True)

    def rendered(self) -> Path:
        """Both trees of one render, kept: a resume never renders over what it may have pushed."""
        out, aside = self.ledger.base / "render", self.ledger.base / ".render"
        if not out.is_dir():
            self.seed("regatta", self.ledger.data["repos"]["regatta"])
            shutil.rmtree(aside, ignore_errors=True)
            try:
                E.render(self.folders / "regatta/modules/shakedown", self.ledger.data["spec"], aside, self.wordlist)
            except (OSError, ValueError) as e:
                raise Red("the render: %s" % e) from None
            os.replace(aside, out)
        return out

    def mirror(self, folder: Path) -> None:
        """The tested commit and its history, packed from the controller's object store, never its working tree."""
        root, commit = self.cli.module_root().parents[1], self.ledger.data["commit"]
        if self.git(root, "rev-parse", "--is-shallow-repository") != "false":
            raise Red("the controller's checkout is shallow: its history cannot be pushed")
        self.git(folder, "init", "-q", "-b", "main", "--template=")
        with tempfile.TemporaryFile(dir=self.ledger.base) as pack, tempfile.TemporaryFile(dir=self.ledger.base) as want:
            want.write((commit + "\n").encode())
            want.seek(0)
            r = subprocess.run(["git", "-C", str(root), "pack-objects", "--stdout", "--revs", "-q"], stdin=want, stdout=pack,
                               stderr=subprocess.DEVNULL, env=self.forge.env, timeout=PUSH_TIMEOUT_S)
            if r.returncode:
                raise Red("the tested commit did not pack")
            pack.seek(0)
            self.git(folder, "index-pack", "--stdin", stdin=pack)
        self.git(folder, "update-ref", "refs/heads/main", commit)
        self.git(folder, "reset", "-q", "--hard")


# ---------------------------------------------------------------- the verbs


def ceiling(cli: Any) -> float:
    """What one run may spend, in USD: the environment's own key, else the night's, else the default."""
    return cli.read_positive_float("env-max") or cli.read_positive_float("night-max") or NIGHT_MAX


def begin(args: argparse.Namespace, cli: Any, ledger: Ledger, hosts: int) -> None:
    """The ledger to build on: the one that stands, or a new one where nothing was made yet."""
    org, labels = cli.read_config_key("env-org"), (cli.read_config_key("logins") or "").split()
    missing = [k for k, v in (("shakedown/env-org", org), ("shakedown/logins", labels)) if not v]
    if missing:
        raise Owed("step 5: %s unset" % " and ".join(missing))
    if any(not N.LABEL.fullmatch(x) for x in labels) or len(set(labels)) != len(labels):
        raise ValueError("shakedown/logins must name distinct login labels")
    apart(cli, org.lower())
    if any("state" in row for row in ledger.data.get("repos", {}).values()):
        held = ledger.data
        if held["org"] != org:
            raise ValueError("the ledger holds %s: `env drop` it before another organization" % held["org"])
        if args.tree and cli._verify_tree_ref(cli.module_root().parents[1], args.tree) != held["commit"]:
            raise ValueError("the ledger holds commit %s: `env drop`, or leave --tree out" % held["commit"][:9])
        if set(held["logins"].values()) != set(labels):   # the hosts are sent the ledger's
            raise ValueError("the ledger holds the logins %s, and shakedown/logins says %s: set the key back, or `env drop` and "
                             "build again" % (" ".join(held["logins"].values()), " ".join(labels)))
        H.names(held, hosts)
        return
    place = kept_at(CREDENTIALS[0][0], cli.read_config_key(CREDENTIALS[0][0]) or CREDENTIALS[0][1])
    stamp = now()
    # The render is scanned against production's words, which hold its login names: the environment's are its own,
    # and `logins` maps each to the controller's label whose token stands behind it (shakedown_hosts.py delivers it).
    logins = {"%s-login-%d" % (org[:28], i): label for i, label in enumerate(labels, 1)}
    spec = E.specification(dict(
        owner=org, node=(cli.read_config_key("env-node") or org[:30].rstrip("-") + "-1") + H.AGENT, logins=list(logins), granted_at=stamp,
        night_max=ceiling(cli),
        week_max=cli.read_positive_float("env-week-max") or WEEK_MAX))
    tree = args.tree or "main"
    commit = cli._verify_tree_ref(cli.module_root().parents[1], tree)
    for folder in ("render", "repos"):   # a pass that made nothing left them
        shutil.rmtree(ledger.base / folder, ignore_errors=True)
    ledger.data = dict(version=1, org=org, tree=tree, commit=commit, hosts={}, started=stamp, spec=spec, logins=logins,
                       token_secret=place, phases={}, repos={})
    H.names(ledger.data, hosts)   # a name no cloud takes is refused before anything is made
    ledger.save()


def state_of(args: argparse.Namespace, cli: Any) -> Path:
    """The state folder, absolute: github-repo and git run from folders inside it."""
    return cli.state_dir(args.state_dir).resolve()


def build(args: argparse.Namespace, cli: Any) -> int:
    cli.require_attended("env build", args.dry_run)
    hosts = manifest(cli)["hosts"]["full"] if args.hosts is None else args.hosts
    if hosts < 0:
        raise ValueError("--hosts is a count")
    if args.dry_run:
        sys.stdout.write(plan(cli, hosts))
        return 0
    state = state_of(args, cli)
    if hosts:
        H.dialled(state)
    with locked(state):
        ledger = Ledger(state)
        begin(args, cli, ledger, hosts)
        return Build(cli, ledger, Path(args.wordlist).expanduser() if args.wordlist else None, hosts).run()


def check(args: argparse.Namespace, cli: Any) -> int:
    """Reads only: neither GitHub nor the ledger is written, so any caller may run it."""
    if args.hosts is not None and not args.owed:
        raise ValueError("--hosts goes with --owed; a check reads what the ledger holds")
    if args.owed:
        m = manifest(cli)
        steps = once(cli, m["hosts"]["full"] if args.hosts is None else args.hosts)
        print(json.dumps([dict(n=i, state=word, why=why, **step) for i, (step, (word, why)) in enumerate(
            zip(m["once"], steps), 1)], indent=2) if args.json else "\n".join(once_lines(m["once"], steps)))
        return 3 if any(word == "owed" for word, _ in steps) else 0
    env = Environment(cli, standing(state_of(args, cli)))
    env.sign_in()
    v = env.rows()
    print(json.dumps(v.rows, indent=2) if args.json else v.text())
    v.settle()
    return 0


def standing(state: Path) -> Ledger:
    ledger = Ledger(state)
    if not ledger.data:
        raise ValueError("no environment under %s: its ledger is absent" % ledger.base)
    return ledger


def drop(args: argparse.Namespace, cli: Any) -> int:
    cli.require_attended("env drop", args.dry_run)
    state = state_of(args, cli)
    if args.dry_run:
        ledger = standing(state)
        for name, row in H.rows_of(ledger.data).items():
            if row["state"] == "dropped":
                print("  would keep %s's sign-in disk, if one was made: %s" % (name, "; ".join(row["disks"])))
            else:
                print("  would drop the host %s (%s) and keep its sign-in disk, if one was made: %s" % (name, row["state"], "; ".join(row["disks"])))
        for name, row in ledger.data["repos"].items():
            if row.get("state") not in (None, "dropped"):   # as `remove` skips them
                print("  would delete %s/%s (%s)" % (ledger.data["org"], name, row["state"]))
        print("  would remove %s, a copy of its ledger kept" % ledger.base)
        return 0
    with locked(state):
        ledger = standing(state)
        later = [k for k in ("spaces", "keys") if ledger.data.get(k)]
        if later:
            raise ValueError("the ledger names %s this drop cannot remove; nothing touched" % ", ".join(later))
        H.rows_of(ledger.data)
        return remove(Environment(cli, ledger))


def remove(env: Environment) -> int:
    """Delete what the ledger made, the hosts first, then a repository at a time; the state folder goes once nothing of it
    is left."""
    ledger, unread = env.ledger, []
    code = env.hosts_made.drop()   # on the project's key alone: a token that no longer reads keeps no host running
    if code:
        return code
    apart(env.cli, env.org.lower())   # it guards the deletes below; the hosts have the ledger and yard-node's own marks
    env.sign_in()
    reads = False   # the token still reads this organization, so a 404 says gone
    for name, row in ledger.data["repos"].items():
        slug = env.org + "/" + name
        if row.get("state") in (None, "dropped"):
            continue
        found = env.forge.repo(slug)
        if not found:   # `making` and `dropping` too: either may stand behind a token that no longer reads
            unread.append(slug)
            continue
        reads = True
        if not env.ours(row, found, None if "id" in row else env.forge.head(slug)):
            print("  FAIL  %s is not the one the ledger made: left" % slug)
            code = 1
            continue
        was = row["state"]
        row["state"] = "dropping"
        ledger.save()
        status, _ = env.forge.api("repos/" + slug, "DELETE")
        gone = status in (200, 404) and vanished(env, slug)   # the answer alone is no proof
        row["state"] = "dropped" if gone else was
        ledger.save()
        if gone:
            print("  dropped %s" % slug)
        elif status in (200, 404):
            print("  owed  %s: its delete answered HTTP %d and it still reads; drop again" % (slug, status))
        else:
            print("  owed  %s: the token may not delete it (HTTP %d); let the organization's members delete repositories, "
                  "or delete it by hand, then drop again" % (slug, status))
        code = code or (0 if gone else 3)
    if unread and not reads:
        print("  owed  %s read 404 and nothing else shows the token still reads %s: renew it, or, where none of them stands "
              "(deleted by hand, or never made), remove %s" % (", ".join(unread), env.org, ledger.base))
        code = code or 3
    elif unread:
        for slug in unread:
            print("  gone  %s reads 404: taken as deleted; if the token covers selected repositories only, look for it" % slug)
    if code:
        return code
    kept = ledger.state / "env-ledgers" / (ledger.data["started"].replace(":", "") + ".json")
    kept.parent.mkdir(parents=True, exist_ok=True)
    ledger.data["dropped"] = now()
    ledger.save()
    shutil.copyfile(ledger.path, kept)
    shutil.rmtree(ledger.base)
    print("dropped the environment%s; its organization, accounts and credentials are kept, and its ledger: %s" % (
        " (not deleted here, only read as gone: %s)" % ", ".join(unread) if unread else "", kept))
    return 0


def vanished(env: Environment, slug: str) -> bool:
    """SLUG reads 404 after its delete, given a moment: GitHub may answer for a deleted one a little longer."""
    for wait in DELETE_SETTLE_S:
        time.sleep(wait)
        if not env.forge.repo(slug):
            return True
    return False


def command(args: argparse.Namespace, cli: Any) -> int:
    try:
        return {"build": build, "check": check, "drop": drop}[args.env_verb](args, cli)
    except (Owed, Red, R.Transport, R.Blocked) as e:
        sys.stderr.write("shakedown env %s: %s%s\n" % (args.env_verb, "owed: " if isinstance(e, Owed) else "", e))
        return 1 if isinstance(e, Red) else 3
