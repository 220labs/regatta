"""The derived backlog. Reads preview S3's words; only `publish`, `hold` and `kill` write the Course branch.

All sources enter through one registry snapshot. Only the explicit output fields leave this
module; raw source records, commands, paths and exceptions never reach the board.
"""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import helmlib

GROUPS = ("sailing", "ready", "word", "blocked", "at_sea")
LIMITS = {"decisions-week": 10, "grace": 60, "week-list-usd": 300,
          "project-share": "equal", "queue-max": 2, "starts-pass": 2, "todo-starts": 1,
          "arm": "off", "model": "off"}
PRIORS = {"version": 1, "source": "backtest 2026-11-06: 297 measured landings, 46 joined by tier",
          "lines": {"worker": 635, "sr-worker": 1081, "human": 0, "todo": 100, "proposal": 400},
          "fixed_list": 12.0, "per_line_list": 0.018, "week_point_list": 27.7572,
          "hours": [2, 3, 4], "checks": 3,
          "accuracy": {"cost_within_x2_pct": 54, "spearman_tier": -0.25, "n": 46}}
STEP_FIELD = re.compile(r"(?:^|[·|])\s*([\w-]+):\s*([^·|]*)")


def load_peer(name):
    path = helmlib.peer(name)
    if not path:
        return None
    loader = importlib.machinery.SourceFileLoader("backlog_peer_" + name.replace("-", "_"), str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    before = sys.path[:]
    try:
        loader.exec_module(mod)
        return mod
    except (Exception, SystemExit):
        return None
    finally:
        sys.path[:] = before


def run(args, cwd=None, timeout=60):
    """No child's stderr or exception text is an output field (it may name a private repo)."""
    try:
        p = subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=timeout)
        return p.stdout if p.returncode == 0 else None
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        return None


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))  # a BOM reads, as ci-provider reads it
    except (OSError, ValueError, UnicodeError):
        return None


def course_url(value):
    """A public Course address: no credentials in the authority; @ is normal in its path."""
    return value if isinstance(value, str) and re.fullmatch(r"https://[A-Za-z0-9.-]+/[^\s?#]*", value) else None


def peer_read(name, args, cwd=None, as_json=True, timeout=60):
    tool = helmlib.peer(name)
    if not tool:
        return None
    value = run([tool, *args], cwd, timeout=timeout)
    if not as_json or value is None:
        return value
    try:
        return json.loads(value)
    except ValueError:
        return None


def limit_value(name, common=None):
    if name not in LIMITS:
        raise ValueError("unknown backlog limit")
    c = common or helmlib._common()
    words, why = c.config_read("helm/backlog-" + name)
    if why:
        raise ValueError("backlog limit unreadable")
    value = " ".join(words).strip() if words else str(LIMITS[name])
    if name == "arm":
        if value not in ("off", "bugs", "on"):
            raise ValueError("backlog switch must be off, bugs, or on")
    elif name == "model":
        if value not in ("off", "on"):
            raise ValueError("backlog switch must be off or on")
    elif name == "project-share":
        if value != "equal":
            parts = value.split(",")
            if not all(re.fullmatch(r"[\w./-]+=\d+(?:\.\d+)?", x) for x in parts):
                raise ValueError("project-share must be equal or repo=weight,repo=weight")
            weights = {k: float(v) for k, v in (x.split("=") for x in parts)}
            if len(weights) != len(parts):
                raise ValueError("project-share names a repo more than once")
            if not all(math.isfinite(w) for w in weights.values()) or not math.isfinite(sum(weights.values())):
                raise ValueError("project-share weights must be finite")
            if sum(weights.values()) <= 0:
                raise ValueError("project-share needs a positive weight")
    else:
        if not re.fullmatch(r"\d+(?:\.\d+)?", value) or not math.isfinite(float(value)):
            raise ValueError("backlog limit must be a finite nonnegative number")
        if name != "week-list-usd" and not value.isdigit():
            raise ValueError("backlog count must be an integer")
    return value


GROUP_KEY = "helm/bug-group-max"


def bug_group_max(common=None):
    """The issue loop's S23: how many open bugs on a lead's file its start carries as riders (GROUP_KEY), read by
    lighthouse's one reader (bin/ops' read_group_max, default 4, ASCII digits alone) so the starter, the desk and the
    lander judge one value; 0 carries none. ValueError, as limit_value's, where it does not read or ops is absent."""
    try:
        reader = getattr(load_peer("ops"), "read_group_max", None)
    except (AttributeError, ImportError, OSError):   # a core with no peer lookup: no reader, so no rider
        reader = None
    if not callable(reader):
        raise ValueError("lighthouse ops absent: helm/bug-group-max has no reader")
    n, why = reader(common or helmlib._common())
    if n is None:
        raise ValueError(why)
    return str(n)


def priors(common):
    """The seed is state, not a repository table a future calibration must edit."""
    p = common.CONFIG / "state" / "helm" / "backlog-priors.json"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        # Written aside and linked into place: a failed or killed write never leaves a short file that every
        # later pass reads as unreadable, and a link never replaces a calibrated file a racing writer made.
        tmp = p.with_name(".%s.%d.tmp" % (p.name, os.getpid()))
        try:
            with tmp.open("w", encoding="utf-8") as f:
                json.dump(PRIORS, f, indent=2)
                f.write("\n")
            os.link(tmp, p)
        except FileExistsError:
            pass
        finally:
            try:
                tmp.unlink()
            except OSError:
                pass
    value = read_json(p)
    if not isinstance(value, dict) or value.get("version") != 1:
        raise ValueError("backlog priors unreadable")
    for k in ("fixed_list", "per_line_list", "week_point_list", "checks"):
        n = value.get(k)
        if isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) or n < 0:
            raise ValueError("backlog priors contain an invalid rate")
    if value["week_point_list"] <= 0:
        raise ValueError("backlog week-point assumption must be positive")
    for k in PRIORS["lines"]:
        n = value.get("lines", {}).get(k)
        if not isinstance(n, int) or isinstance(n, bool) or n < 0:
            raise ValueError("backlog priors contain invalid lines")
    if not isinstance(value.get("hours"), list) or len(value["hours"]) != 3 or not all(
            isinstance(n, (int, float)) and not isinstance(n, bool) and math.isfinite(n) and n >= 0 for n in value["hours"]):
        raise ValueError("backlog priors contain invalid hours")
    return value


class ScopeRefused(ValueError):
    """A fixed refusal that names no path, printed as it is."""


class Fence:
    def __init__(self, common, scope=None):
        self.common = common
        self.reg, self.torn = common.read_registry()  # exactly one read, passed to every scope judge
        self.reg = self.reg or {}
        self.scope = scope
        self.scopes = self.reg.get("scopes") or {}
        self.conf = {n: s for n, s in self.scopes.items() if isinstance(s, dict) and s.get("confidential") is True}
        # The shared view obeys Helm's guarded-name policy too, and so does an open scope's read: nothing
        # keeps it home, so its stdout is as shared as the board's. Only a confidential scope's read, held
        # to that scope's own folder below, keeps the guarded names. Scope membership stays on this
        # reader's snapshot, rather than re-reading through the gate.
        self.shared = shared = scope is None or scope not in self.conf
        self.blind = shared and helmlib.guard_unread(include_scopes=False)
        self.hidden_repos = set()
        words = set(self.conf)
        if shared:
            words.update(helmlib.GUARDED)
        own = set()  # a scoped read keeps its own scope's names: it is read inside that scope
        roots = [Path(r).expanduser() for r in (getattr(common, "PROJECTS", None), Path.home()) if r]
        repos = self.reg.get("repos") or {}
        parts_by = {}
        for n, sc in self.conf.items():
            parts = parts_by.setdefault(n, set())
            for key in repos:
                if self.matches(key, n, sc):
                    self.hidden_repos.add(key)
                    parts.update(str(key).strip("/").split("/"))
        # Open is what the fence admits: a guarded repo the registry lists, or one fenced only by where it
        # lives (a scope's folder entry), is not. Read before the entries, whose location phrases yield to it.
        base = getattr(common, "PROJECTS", None)
        open_keys = [str(key).strip("/") for key in repos if key not in self.hidden_repos
                     and not (shared and helmlib.guarded(key, include_scopes=False))
                     and not (base and self.source_hidden(Path(base).expanduser() / str(key)))]
        open_cf = {k.casefold() for k in open_keys}
        for n, sc in self.conf.items():
            parts = parts_by[n]
            for entry in sc.get("repos") or []:
                # Absolute members and literal/glob path fragments must be scrubbed too. The folders an
                # absolute entry passes through (the projects folder, the home) name no scope: they are
                # cut as a prefix of that entry only, so a scope named like one of them is still a word.
                path = Path(str(entry)).expanduser()
                for root in roots:
                    if path.is_absolute() and path != root and root in path.parents:
                        path = path.relative_to(root)
                        break
                # A name is a word: a one-part entry, a fully literal entry's last part, every literal part
                # after the first glob (`clients/*/acme`'s `acme`), and the folder a bare `*` or `**` lists
                # (`clients/acme/*`'s `acme`). The folders that lead to it name a location (a literal
                # `clients/acme/api`'s `acme` included: list a member key to make it a word): two or more are one
                # phrase (`demo/docs/sealed-*`'s `demo/docs`), since `docs` as a word would rewrite every open
                # item that says it; a phrase the scrub would find inside an open repo's key yields, or it
                # would rename that repo `<scope>`. A registry key's parts are words.
                ps = [w for w in path.as_posix().strip("/").split("/") if w]
                glob = [i for i, w in enumerate(ps) if any(c in w for c in "*?[]")]
                if len(ps) <= 1 or "/".join(ps) in repos:
                    parts.update(w for w in ps if not any(c in w for c in "*?[]"))
                    continue
                g = glob[0] if glob else len(ps)
                lead = ps[:g] if glob else ps[:-1]
                parts.update(w for i, w in enumerate(ps) if i > g and i not in glob)
                if not glob:
                    parts.add(ps[-1])
                phrase = "/".join(lead).casefold()
                if glob and ps[g] in ("*", "**") and lead:
                    parts.add(lead[-1])
                if len(lead) == 1:
                    parts.add(lead[0])
                elif lead and not any(re.search(r"(?<![^\W_])" + re.escape(phrase) + r"(?![^\W_])", k, re.I) for k in open_cf):
                    parts.add("/".join(lead))
            (own if n == scope else words).update(parts)
        # A shared read (an open scope's included) keeps every word: its own scope's name may also be a
        # guarded name or a confidential key's part, which must not print in the clear.
        words -= (own - set(self.conf)) | (set() if shared else {scope})
        # A part an open repo also has (the parent folder `org` of a hidden `org/secret` beside an open
        # `org/public`) names no scope: as a word it would rename the open repo `<scope>/public`, and the
        # next pass's refence() would drop its items. Scope names, and guarded names on the shared view,
        # always stay words, bar inside an open repo's own key, which scrub() spares whole (below): that
        # name is public as the open repo's. Case-folded, as the pattern matches.
        keep = {w.casefold() for w in set(self.conf) | (set(helmlib.GUARDED) if shared else set())}
        open_fold = {w.casefold() for k in open_keys for w in k.split("/")} - keep
        words = {w for w in words if w.casefold() not in open_fold}
        words.discard("")
        words.discard("~")
        # Whole words at both ends: only a letter or a digit beside a match refuses it, so a word glued
        # after `-` or `_` (a branch topic) is scrubbed, while a two-letter part never rewrites the inside
        # of an ordinary word ("done", "ready"). A word fused with no separator ("mysealed") is the
        # accepted gap.
        self.pattern = re.compile(r"(?<![^\W_])(?:" + "|".join(re.escape(w) for w in sorted(words, key=lambda x: (-len(x), x))) +
                                  r")(?![^\W_])", re.I) if words else None
        # An open repo's key is one token, `-` and `_` included: a word the scrub finds inside it (`acme` in an
        # open `clients/acme-tools` beside a confidential `clients/acme/*`, or in an open `acme-site` beside a
        # scope `acme`) would rename it `<scope>-tools`, and the next pass's refence() would drop its items
        # (issue [backlog-s4-reads]). scrub() spares a match lying wholly inside such a key's span, which is
        # the verifier's mask-then-restore without its hole: a literal mask would cut a confidential word that
        # runs past the key (`acme-site-ops`) and print it. A key with a part that is a kept word (an open
        # `org/acme` beside scope `acme`) is not spared: that word stays a word, as above.
        spared = sorted({k for k in open_keys if k and not any(p.casefold() in keep for p in k.split("/"))},
                        key=lambda x: (-len(x), x))
        self.open_spans = re.compile(r"(?<![^\W_])(?:" + "|".join(re.escape(k) for k in spared) + r")(?![^\W_])",
                                     re.I) if spared and self.pattern else None
        self.fenced_items = 0
        self.fenced_repos = set()
        if scope is not None and (self.torn or scope not in self.scopes):
            raise ValueError("backlog scope cannot be judged")
        if scope in self.conf:
            # Read only from inside the scope, on every host, its yard included: a session's stdout is
            # mirrored unless its folder is a confidential root (sheep_gate), and a backlog key is no path
            # the gate's text scan knows. The yard's unattended road is S4's job (issue [backlog-s4-reads]).
            # The folder must be one sheep_gate itself holds (a worktree outside its checkout is not, nor a
            # folder a `*` glob entry takes), and inside the scope: by itself, or by its checkout when the
            # folder sits at or under that checkout, so a subfolder of the scope's repo reads.
            sc = self.scopes[scope]
            here = Path.cwd()
            cands = [str(here)]
            top = getattr(common, "git_checkout", lambda p: None)(str(here))
            try:
                gate = helmlib._sheep_gate
                held = gate is not None and bool(gate.private_reason(cwd=str(here)))
                if top:
                    t, h = Path(top).resolve(), here.resolve()
                    if h == t or t in h.parents:
                        cands.append(top)
            except Exception:
                held = False
            if not held or not any(self.matches(c, scope, sc) for c in cands):
                raise ScopeRefused("helm backlog: a confidential scope's backlog is read only inside that scope")

    def matches(self, repo, name, sc):
        try:
            return bool(self.common.scope_of_repo(str(repo), reg={"scopes": {name: sc}})[0])
        except Exception:
            self.torn = True
            return True

    def hidden(self, repo=None, scope=None):
        if self.torn or self.blind:
            return True
        if self.shared and helmlib.guarded(repo, include_scopes=False):
            return True
        if scope is not None and not isinstance(scope, str):
            return True
        if scope is not None and scope not in self.scopes:
            return True
        if self.scope:
            chosen = self.scopes[self.scope]
            if scope and scope != self.scope:
                return True
            if repo and not self.matches(repo, self.scope, chosen):
                return True
            # An overlapping confidential scope must still hold this scope's view.
            return any(n != self.scope and self.matches(repo, n, s) for n, s in self.conf.items()) if repo else False
        if scope in self.conf:
            return True
        return any(self.matches(repo, n, s) for n, s in self.conf.items()) if repo else False

    def source_hidden(self, path):
        """Judge the source and its directories before reducing it to a repository key.

        The resolved spelling includes directories hidden behind a public symlink.
        Scope membership still uses the single snapshot and the core's matcher.
        """
        try:
            try:
                paths = (Path(path), Path(path).resolve())
            except RuntimeError:
                return True   # a symlink loop resolves to nothing: skip this path alone, the pass stands
            return self.torn or self.blind or (self.shared and any(
                helmlib.guarded(str(p), include_scopes=False) for p in paths)) or any(
                name != self.scope and self.matches(str(location), name, sc)
                for p in paths for location in (p, *p.parents) for name, sc in self.conf.items())
        except OSError:
            self.torn = True
            return True

    def key_hidden(self, key):
        """A repo key judged as Sources judges its checkout: by name, by where it lives, and by the name
        its resolved location has, so a repo moved under a confidential folder is hidden by key alone."""
        if self.hidden(key):
            return True
        base = getattr(self.common, "PROJECTS", None)
        if not base:
            return False
        root = Path(base).expanduser() / key
        if self.source_hidden(root):
            return True
        try:
            return self.hidden(self.common.repo_key(str(root.resolve())))
        except Exception:
            self.torn = True
            return True

    def scrub(self, value):
        if isinstance(value, str):
            if not self.pattern:
                return value
            opens = getattr(self, "open_spans", None)   # a fence built bare (__new__, a suite's) spares nothing
            spans = [m.span() for m in opens.finditer(value)] if opens else []
            if not spans:
                return self.pattern.sub("<scope>", value)
            return self.pattern.sub(lambda m: m.group(0) if any(a <= m.start() and m.end() <= z for a, z in spans)
                                    else "<scope>", value)
        if isinstance(value, list):
            return [self.scrub(x) for x in value]
        if isinstance(value, dict):
            # public()'s own field names are the schema the view reads; only data keys
            # (a lane's or a source's name) can carry a scope's word. A fixed-vocabulary value
            # (a group, a kind) is the view's filter: rewriting it would drop the item from every section.
            return {(k if k in SCHEMA_KEYS else self.scrub(k)):
                    (v if k in VOCAB_KEYS and (v is None or isinstance(v, (str, list))) and
                     all(isinstance(x, str) and x in VOCAB for x in ([v] if isinstance(v, str) else v or []))
                     else self.scrub(v)) for k, v in value.items()}
        return value

    def outside(self, repo=None, scope=None):
        """A scoped read's row that is merely out of view: the chosen scope does not hold it, and neither its
        repo nor its label is confidential. It is left out uncounted; anything else hidden is counted."""
        if not self.scope or self.torn or self.blind or (repo is None and scope is None):
            return False
        if scope is not None and (not isinstance(scope, str) or scope not in self.scopes or scope in self.conf):
            return False
        if repo is None:
            return scope != self.scope
        # S's own repo is in view unless its label names another open scope; confidential is judged
        # against every scope but the one being read
        if (scope is None or scope == self.scope) and self.matches(repo, self.scope, self.scopes[self.scope]):
            return False
        return not any(n != self.scope and self.matches(repo, n, s) for n, s in self.conf.items()) and not self.torn

    def out_of_view(self, key):
        """A key a scoped read leaves out only because the chosen scope does not hold it: outside() by name, and
        none of key_hidden()'s other legs (the guarded names a shared read keeps, where its checkout lives, the
        name its resolved location has). The bug source's logbook gate reads it (S9's narrow round)."""
        if not self.outside(key) or (self.shared and helmlib.guarded(key, include_scopes=False)):
            return False
        base = getattr(self.common, "PROJECTS", None)
        if not base:
            return True
        root = Path(base).expanduser() / key
        if self.source_hidden(root):
            return False
        try:
            resolved = self.common.repo_key(str(root.resolve()))
        except Exception:  # cq: broad-except any failure to resolve fails closed (torn), as key_hidden does
            self.torn = True
            return False
        return not resolved or resolved == key or not self.hidden(resolved) or self.outside(resolved)

    def take(self, repo=None, scope=None):
        if self.hidden(repo, scope) and self.outside(repo, scope):
            return False
        if self.hidden(repo, scope):
            self.fenced_items += 1
            if repo:
                self.fenced_repos.add(str(repo))
            return False
        return True


def item(repo, kind, key, title, **fields):
    return dict({"key": key, "project": repo, "kind": kind, "title": title, "source": key,
                 "tier": None, "after": [], "human": False, "blocked": False, "blocked_why": None,
                 "at_sea": False, "class_sails": False, "word_why": None, "decisions": 0,
                 "lines": None, "citations": [], "origins": [kind]}, **fields)


def citations(text):
    """Only explicit item keys fold; a bare step mentioned in prose is not an identity."""
    return re.findall(r"[\w./-]+:(?:[\w./-]+\.md#S\d+|TODO\.md\[[\w-]+\])|"
                      r"ideas:proposals/[\w-]+|evolve:[\w-]+|tidy:[\w-]+:[\w./:#-]+", text)


def fold(items):
    by_key = {}
    for i in items:
        if i["key"] not in by_key:
            by_key[i["key"]] = i
        else:
            old = by_key[i["key"]]
            old["at_sea"] |= i["at_sea"]
            old["origins"] = sorted(set(old["origins"] + i["origins"]))
            if "sea_by" in old or "sea_by" in i:
                old["sea_by"] = sorted(set(old.get("sea_by") or []) | set(i.get("sea_by") or []))
    # A cycle has no canonical parent: retain its units. Resolve chains before deleting children.
    parents = {k: next((c for c in i["citations"] if c in by_key and c != k), None) for k, i in by_key.items()}
    for key in list(by_key):
        seen, dest = {key}, parents[key]
        while dest and dest not in seen and parents.get(dest):
            seen.add(dest)
            dest = parents[dest]
        if dest and dest not in seen:
            src, target = by_key[key], by_key[dest]
            target["at_sea"] |= src["at_sea"]
            target["origins"] = sorted(set(target["origins"] + src["origins"]))
            if "sea_by" in target or "sea_by" in src:
                target["sea_by"] = sorted(set(target.get("sea_by") or []) | set(src.get("sea_by") or []))
    return [v for k, v in by_key.items() if not parents[k] or _cyclic(k, parents)]


def _cyclic(key, parents):
    seen, p = {key}, parents[key]
    while p:
        if p in seen:
            return True
        seen.add(p)
        p = parents.get(p)
    return False


def estimate(i, prior, ratio, ci):
    human = i["human"]
    n = i["lines"] if i["lines"] is not None else prior["lines"].get(i["tier"] or i["kind"], 400)
    # a run costs at least its fixed part: a `lines: 0` step is no free start (S4 spends on this figure)
    cost = round(prior["fixed_list"] + prior["per_line_list"] * n, 2) if n or not human else 0.0
    minutes = 35 if not human and re.search(r"\b(linux|ci|circleci|runner)\b", i["title"], re.I) else 0
    price = ci.get("usd_per_minute")
    basis = "doc" if i["lines"] is not None else "prior" if i["tier"] in ("worker", "sr-worker", "human") else "prior (unmeasured)"
    if i["kind"] == "bug" and i.get("size") in ("xs", "s", "m", "l"):
        basis = "Size " + i["size"]
    return {"lines": n, "lines_from": basis,
            "cost_list": cost, "cost_eff": round(cost * ratio, 4) if ratio is not None else None,
            "week_points": round(cost / prior["week_point_list"], 2),
            "runs": 0 if human else 1, "run_hours": 0 if human else prior["hours"][0 if n < 300 else 1 if n < 1000 else 2],
            "checks": 0 if human else prior["checks"], "ci_minutes": minutes,
            "money_usd": round(minutes * price, 4) if minutes and price is not None else None if minutes else 0,
            "decisions_before": i["decisions"], "asks_during": None}


LIFT_MAX = 6   # the account drain's seam (account-drain S6): a pass with slack raises these to 6 at most
LIFTED = ("starts-pass", "queue-max")


def lifted(limits, extra):
    """LIMITS with starts-pass and queue-max raised by EXTRA starts for one pass, to LIFT_MAX at most, never lowered,
    and an owner's 0 left at 0 (a word, never a floor to lift from): the room the drain plan's slack gives
    (backlog_start's drain_room); EXTRA 0 is LIMITS as they are."""
    out = dict(limits)
    for k in LIFTED if extra and extra > 0 else ():
        v = int(limits[k])
        out[k] = str(max(v, min(LIFT_MAX, v + int(extra)))) if v else limits[k]
    return out


def rank(items, limits):
    projects = sorted({i["project"] for i in items})
    envelope = float(limits["week-list-usd"])
    weights = dict(x.split("=") for x in limits["project-share"].split(",")) if limits["project-share"] != "equal" else {}
    # a project the line does not name weighs the named average, whatever their scale (`a=0.7,b=0.3`
    # or `a=70,b=30`), never weight 1 against fractions; a line naming one project is so the same as equal
    named = [float(w) for w in weights.values()]
    usual = sum(named) / len(named) if named else 1
    weights = {p: float(weights[p]) if p in weights else usual for p in projects}
    scale = max(weights.values(), default=0) or 1
    weights = {p: w / scale for p, w in weights.items()}
    total = sum(weights.values()) or 1
    share = {p: envelope * (weights[p] / total) for p in projects}
    if not all(math.isfinite(s) for s in share.values()):
        raise ValueError("backlog calculated shares must be finite")
    spent = {p: 0.0 for p in projects}
    pools = {p: sorted([i for i in items if i["project"] == p and i["class_sails"] and not i["decisions"]
                       and not i["blocked"] and not i["at_sea"]], key=lambda i: (i["kind"] != "bug", i["est"]["cost_list"], i["key"])) for p in projects}
    order = []
    while any(pools.values()):
        for p in projects:
            if pools[p]:
                order.append(pools[p].pop(0))
    room, sailing = envelope, 0
    for n, i in enumerate(order, 1):
        cost, p = i["est"]["cost_list"], i["project"]
        fits = (spent[p] + cost <= share[p] and cost <= room and sailing < int(limits["starts-pass"])
                and sailing < int(limits["queue-max"]))
        i["rank"], i["group"] = n, "sailing" if fits else "ready"
        if fits:
            sailing += 1
            spent[p] += cost
            room -= cost
    for i in items:
        if i["at_sea"]:
            i["group"] = "at_sea"
        elif i.get("barred"):
            i["group"] = "blocked"
        elif i["decisions"] or not i["class_sails"]:
            i["group"] = "word"
        elif "group" not in i:
            i["group"] = "blocked"
    # an unread step status is a doc to fix, not a decision: it ranks after every real word
    words = sorted((i for i in items if i["group"] == "word"), key=lambda i: (i.get("word_why") == "step status unread", i["kind"] != "step", i["human"],
                                                                                i["est"]["cost_list"], i["key"]))
    for n, i in enumerate(words):
        i["rank"] = n + 1
    mark_shown(words, limits)
    for g in GROUPS:
        group = sorted((i for i in items if i["group"] == g), key=lambda i: (i.get("rank", 10**9), i["est"]["cost_list"], i["key"]))
        for n, i in enumerate(group, 1):
            i["rank"] = n
    # JSON, Markdown and the board consume this same list in order. Assigning a
    # rank alone would leave the visible rows in their source/doc enumeration order.
    items.sort(key=lambda i: (GROUPS.index(i["group"]), i["rank"]))
    return [{"name": p, "share_list": round(share[p], 2), "spent_list": round(spent[p], 2),
             "items": sum(i["project"] == p for i in items), "synthetic": False} for p in projects]


def mark_shown(words, limits):
    """The decisions-week cap shows the words the Course can ask. A bug is asked there only on S19's road (an
    approvable one, the one bug left unblocked in the word group, as choose() reads it): such a bug takes a slot as any
    askable word does; every other bug is the desk's to judge, always shown, taking none (S9's landing review)."""
    n = 0
    for i in words:
        if i.get("kind") == "bug" and i.get("blocked"):
            i["shown"] = True
        else:
            i["shown"] = n < int(limits["decisions-week"])
            n += 1


# The only fields permitted in stdout, backlog.json and the inlined snapshot. New raw fields
# require a deliberate addition here. Scope scrubbing runs AFTER this projection, including keys.
EST_FIELDS = "lines lines_from cost_list cost_eff week_points runs run_hours checks ci_minutes money_usd decisions_before asks_during".split()
ITEM_FIELDS = "key project kind title source tier after human blocked blocked_why at_sea word_why group rank shown origins approval sail_after issue_ref issue_url desk_verdict wait_why size".split()
VOCAB_KEYS = frozenset(("group", "kind", "lines_from", "origins", "tier"))
# The words those fields take; a value outside this list is scrubbed like any text.
VOCAB = frozenset(GROUPS + ("step", "todo", "bug", "proposal", "evolve", "tidy", "doc", "prior", "prior (unmeasured)",
                            "worker", "sr-worker", "principal-worker", "human"))
SCHEMA_KEYS = frozenset(EST_FIELDS + ITEM_FIELDS + list(GROUPS) + list(LIMITS) + list(PRIORS["accuracy"]) + """as_of mode items_real counts counts_real fenced repos items projects name share_list spent_list synthetic
    limits accuracy sources budgets attention allowance_decisions used_decisions tokens auto_list_week auto_list_used
    in_flight_list ratio infra queue_waiting queue_running backlog_queued start_floor claude codex antigravity money
    lanes lane usd_per_minute state rate_state course path url est lift""".split())


def public(doc, fence):
    if fence.blind:
        return empty("repository guards unreadable; every source fenced")
    def pick(value, keys):
        return {k: value[k] for k in keys if isinstance(value, dict) and k in value}
    out = pick(doc, ("as_of", "mode", "items_real"))
    out.update({k: pick(doc.get(k), GROUPS) for k in ("counts", "counts_real")})
    out["fenced"] = pick(doc.get("fenced"), ("repos", "items"))
    out["projects"] = [pick(p, ("name", "share_list", "spent_list", "items", "synthetic")) for p in doc.get("projects", [])]
    out["limits"] = pick(doc.get("limits"), LIMITS)
    if isinstance(doc.get("lift"), dict):
        out["lift"] = pick(doc["lift"], LIFTED)
    out["accuracy"] = pick(doc.get("accuracy"), PRIORS["accuracy"])
    out["sources"] = {k: v for k, v in (doc.get("sources") or {}).items() if isinstance(v, str)}
    b = doc.get("budgets") or {}
    infra = pick(b.get("infra"), ("queue_waiting", "queue_running", "backlog_queued"))
    infra["start_floor"] = pick((b.get("infra") or {}).get("start_floor"), ("claude", "codex", "antigravity"))
    lanes = (b.get("money") or {}).get("lanes") or {}
    out["budgets"] = {"attention": pick(b.get("attention"), ("allowance_decisions", "used_decisions")),
                      "tokens": pick(b.get("tokens"), ("auto_list_week", "auto_list_used", "in_flight_list", "ratio")),
                      "infra": infra, "money": {"lanes": {k: pick(v, ("lane", "usd_per_minute", "state", "rate_state")) for k, v in lanes.items()}}}
    out["course"] = pick(doc.get("course"), ("path", "url", "state"))
    out["items"] = [dict({k: i.get(k) for k in ITEM_FIELDS}, est={k: i["est"].get(k) for k in EST_FIELDS}) for i in doc.get("items", [])]
    return fence.scrub(out)


def doc_hidden(i, fence):
    """A step's doc judged where it lives, as Sources.steps judged it before reading its text."""
    m = re.match(r"([^:]+):(.+\.md)#S\d+$", str(i.get("key") or ""))
    base = getattr(fence.common, "PROJECTS", None)
    if i.get("kind") != "step" or not m or not base:
        return False
    root = Path(base).expanduser() / i["project"]
    if "<scope>" in m.group(2):
        # an open doc whose file name holds a scrubbed word: find it by its scrubbed path (names only, no
        # text read), and keep the item only when exactly one such doc is there and passes the fence
        try:
            hits = [p for p in sorted(set(root.glob("*.md")) | set(root.glob("docs/**/*.md")))
                    if fence.scrub(p.relative_to(root).as_posix()) == m.group(2)]
        except OSError:
            return True
        return len(hits) != 1 or fence.source_hidden(hits[0])
    return fence.source_hidden(root / m.group(2))


EXTERNAL_KINDS = ("proposal", "evolve", "tidy", "bug")


def refence(doc, fence):
    """A backlog written by an earlier pass, judged again by `fence`: an item whose project is hidden now
    goes, and every field is projected and scrubbed as public() does; empty when the fence cannot judge."""
    if fence.torn:
        return empty("scope registry unreadable; every source fenced")
    if fence.blind:
        return empty("repository guards unreadable; every source fenced")
    # An external row (a proposal, an evolve or tidy candidate) was judged by scope labels backlog.json does
    # not carry; it cannot be judged again here, so it goes and returns with the next fresh build
    rows = [i for i in doc.get("items") or [] if isinstance(i, dict) and isinstance(i.get("project"), str)
            and "<scope>" not in i["project"] and not fence.key_hidden(i["project"]) and not doc_hidden(i, fence)]
    items = [i for i in rows if i.get("kind") not in EXTERNAL_KINDS]
    projects = [p for p in doc.get("projects") or [] if isinstance(p, dict) and isinstance(p.get("name"), str)
                and "<scope>" not in p["name"] and not fence.key_hidden(p["name"])]
    b = dict(doc.get("budgets") or {}) if isinstance(doc.get("budgets"), dict) else {}
    money = dict(b.get("money") or {}) if isinstance(b.get("money"), dict) else {}
    lanes = money.get("lanes") if isinstance(money.get("lanes"), dict) else {}
    money["lanes"] = {k: v for k, v in lanes.items() if isinstance(k, str) and "<scope>" not in k and not fence.key_hidden(k)}
    b["money"] = money
    if fence.torn:   # a judge failed partway: no partial output, as build()
        return empty("scope registry unreadable; every source fenced")
    for i in items:
        i["est"] = i.get("est") if isinstance(i.get("est"), dict) else {}
    old = len(doc.get("items") or [])
    fenced = dict(doc.get("fenced") or {}) if isinstance(doc.get("fenced"), dict) else {}
    if isinstance(fenced.get("items"), int):
        fenced["items"] += old - len(rows)   # the fence's drops only: an external row is not confidential
    counts = {g: sum(i.get("group") == g for i in items) for g in GROUPS}
    # a project's row counts what is left of it, and what its sailing items spend
    def cost(i):
        c = (i.get("est") or {}).get("cost_list")
        return c if isinstance(c, (int, float)) and math.isfinite(c) else 0
    projects = [dict(p, items=sum(i["project"] == p["name"] for i in items),
                     spent_list=round(sum(cost(i) for i in items if i["project"] == p["name"] and i.get("group") == "sailing"), 2))
                for p in projects]
    return public(dict(doc, items=items, projects=projects, budgets=b, fenced=fenced, counts=counts,
                       counts_real=counts, items_real=len(items)), fence)


def build(repos=None, scope=None, course_state=None, fence=None, keep=None, fetch_entries=False, bar=None, extra=0):
    """The public backlog. KEEP, a dict, also receives the applied doc before its projection (`raw`, with each read
    repo's root under `roots`) and the fence: the starter judges a start by fields the page never shows. BAR, the
    starter's, is item, root, CI lanes -> why it could never start the item, or None: such an item is blocked before
    rank() fills Sailing next, so it holds no slot the items behind it could take. EXTRA, the starter's too, is the
    starts the drain plan's slack grants this pass (lifted()): Sailing next fills to the lifted limits, while the doc's
    `limits` stay the owner's."""
    from backlog_sources import Sources
    import backlog_course
    common = fence.common if fence is not None else helmlib._common()
    fence = fence if fence is not None else Fence(common, scope)
    if fence.torn:
        return empty("scope registry unreadable; every source fenced")
    if fence.blind:
        return empty("repository guards unreadable; every source fenced")
    limits = {k: limit_value(k, common) for k in LIMITS}
    prior = priors(common)
    sources = Sources(common, fence, repos, fetch_entries=fetch_entries)
    items = fold(sources.collect())
    if fence.torn:  # a scope judge failed while walking: no partial output
        return empty("scope registry unreadable; every source fenced")
    ratio = common.cost_ratio()[0]
    ci = sources.ci()
    for i in items:
        i["est"] = estimate(i, prior, ratio, ci.get(i["project"], {}))
    state = backlog_course.load() if course_state is None else course_state
    now = dt.datetime.now(dt.timezone.utc).timestamp()
    backlog_course.constrain(items, state, now)
    if bar is not None:
        for i in items:
            why = None if i["blocked"] else bar(i, sources.repos.get(i["project"]), ci)
            if why:   # `barred` (never public): blocked even where the item owes a word, so no page asks for one
                i.update(blocked=True, blocked_why=why, barred=True)
    lift = lifted(limits, extra)
    projects = rank(items, lift)
    doc = {"as_of": dt.datetime.now(dt.timezone.utc).isoformat(), "mode": "read-only preview",
                   "counts": {g: sum(i["group"] == g for i in items) for g in GROUPS},
                   "counts_real": {g: sum(i["group"] == g for i in items) for g in GROUPS}, "items_real": len(items),
                   "fenced": {"repos": len(fence.fenced_repos), "items": fence.fenced_items}, "items": items,
                   "projects": projects, "limits": limits, "accuracy": {k: prior.get("accuracy", {}).get(k) for k in PRIORS["accuracy"]},
                   "sources": sources.states,
                   "budgets": {"attention": {"allowance_decisions": int(limits["decisions-week"]), "used_decisions": None},
                               "tokens": {"auto_list_week": float(limits["week-list-usd"]), "auto_list_used": None, "in_flight_list": None, "ratio": ratio},
                               "infra": sources.infra(), "money": {"lanes": ci}},
                   "course": {"path": "docs/backlog/backlog.md", "url": sources.course_url(), "state": "not built"}}
    if lift != limits:   # the pass's lifted starts-pass and queue-max: choose() offers sails up to them (S6)
        doc["lift"] = {k: lift[k] for k in LIFTED}
    doc = backlog_course.apply(doc, state, now)
    if keep is not None:
        keep.update(raw=dict(doc, roots={k: str(v) for k, v in sources.repos.items()}), fence=fence)
    return public(doc, fence)


PASS_MAX_AGE = 2 * 3600   # the starter's pass is hourly: past two hours the board builds its own again


def pass_path(common=None):
    return (common or helmlib._common()).CONFIG / "state" / "helm" / "backlog-pass.json"


def pass_sig(fence):
    """What a public doc's fencing depended on: the registry snapshot and the guarded names."""
    import hashlib
    return hashlib.sha256(json.dumps([fence.reg, sorted(helmlib.GUARDED)], sort_keys=True, default=str).encode()).hexdigest()


def write_pass(doc, fence, now):
    p = pass_path(fence.common)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(".%s.%d.tmp" % (p.name, os.getpid()))
    tmp.write_text(json.dumps({"at": now, "sig": pass_sig(fence), "doc": doc}, ensure_ascii=False, sort_keys=True),
                   encoding="utf-8")
    os.replace(tmp, p)


def read_pass(fence, now):
    """The starter pass's public backlog, so the board's 5-minute pass builds nothing while the hourly pass runs here
    (issue [backlog-s4-reads]): whole while under PASS_MAX_AGE and fenced by the registry and guards that read now;
    judged again by refence() when they changed (its external rows then wait for a fresh build); None when absent,
    stale or unreadable, and the board builds its own."""
    if fence.torn or fence.blind:
        return None
    rec = read_json(pass_path(fence.common))
    if not isinstance(rec, dict) or not isinstance(rec.get("doc"), dict) or not isinstance(rec.get("at"), (int, float)) \
            or isinstance(rec["at"], bool) or not 0 <= now - rec["at"] < PASS_MAX_AGE:
        return None
    return public(rec["doc"], fence) if rec.get("sig") == pass_sig(fence) else refence(rec["doc"], fence)


def empty(why):
    return {"as_of": dt.datetime.now(dt.timezone.utc).isoformat(), "mode": "read-only preview", "items": [],
            "counts": {g: 0 for g in GROUPS}, "counts_real": {g: 0 for g in GROUPS}, "items_real": 0,
            "projects": [], "fenced": {"repos": None, "items": None}, "sources": {"registry": why},
            "budgets": {}, "limits": {}, "accuracy": {}, "course": {"path": "docs/backlog/backlog.md", "url": None, "state": "not built"}}


def markdown(doc):
    lines = ["# Backlog", "", "Read-only preview. Nothing started; Course words are read by the publish pass.", ""]
    lines += ["%s: %s" % (k, v) for k, v in doc["sources"].items() if v != "ok"]
    for g, label in zip(GROUPS, ("Sailing next (estimate preview)", "Ready, waiting their turn", "Needs your word", "Blocked", "At sea")):
        lines.extend(["", "## " + label, ""])
        for i in doc["items"]:
            if i["group"] == g:
                # Markdown is text too: strip line breaks and escape link / HTML delimiters.
                clean = lambda s: re.sub(r"([\\`*_[\]<>|])", r"\\\1", str(s or "").replace("\n", " "))
                e = i["est"]
                price = "$%.2fe" % e["cost_eff"] if e["cost_eff"] is not None else "effective cost unread"
                lines.append("- %s — %s · %s · %s" % (clean(i["title"]), clean(i["key"]), price,
                             clean(i["blocked_why"] or i["word_why"] or "")))
    lines.extend(["", "Confidential: %s items (no units listed)." % ("unknown" if doc["fenced"]["items"] is None else doc["fenced"]["items"]),
                  "", "Answers: docs/backlog/backlog.md (Course doc; S3).", "",
                  "Week points and run hours are assumptions; asks during a build are unmeasured.", ""])
    return "\n".join(lines)


class LimitRefused(Exception):
    """A trial read that refuses the value: `regatta limit` reads exit 2 as a refusal, 1 as could not tell."""


def command(args):
    action = getattr(args, "action", None)
    if getattr(args, "dry_run", False) and action != "start":
        raise ScopeRefused("helm backlog: --dry-run is the starter's alone")
    if action:
        import backlog_course
        if args.limit or args.scope or (action in ("publish", "start") and args.key):
            raise backlog_course.Refused("helm backlog: Course words take no --limit, --scope or extra key")
        if action == "start":
            import backlog_start
            return backlog_start.run_pass(args)
        if action == "approve":
            return backlog_course.approve(args)
        return backlog_course.publish(args) if action == "publish" else backlog_course.narrow(args)
    if args.limit:
        try:
            value = bug_group_max() if args.limit == GROUP_KEY else limit_value(args.limit.removeprefix("helm/backlog-"))
        except ValueError as e:
            if str(e) == "backlog limit unreadable":
                raise
            # the messages are fixed strings: no path, no repo
            print("helm backlog: %s" % e, file=sys.stderr)
            raise LimitRefused() from None
        print(value)
        return
    doc = build(args.repo, args.scope)
    print(json.dumps(doc, ensure_ascii=False, sort_keys=True) if args.json else markdown(doc))
