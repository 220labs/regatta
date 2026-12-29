"""The blueprint: the committed Markdown file that says how to build one ship, its graph in the
front matter and each step's brief in a `## <id>` section (docs/record/orchestration-orca-2026-10-15.md section 4, Q1 and Q2;
build step B6). `wharf check` validates and prints it; `wharf apply --dry-run` diffs it against Orca
and the plan; B7's live `wharf apply` compiles it into one Orca Run (a Task per step, a gate per
decision) with what this module computes: the order, the spec each Task carries, the digest.

    docs/blueprints/<yyyy-mm-dd>-<topic>.md

    ---
    ship: <topic>                        the ship it builds; the file's name ends in it
    repo: shop                           a name under ~/projects, or an absolute path
    skipper: regatta                     optional: the session that laid the keel and coordinates
                                         the ship (wharf-on-orca D3-A); `manager:` is read the same;
                                         `scope`: the scope's lease holder (S4), never the sender
    sent_by: <session id>                optional: who sent it (`helm send`), not its skipper
    merge: yes                           optional, yes (the default) or no: whether its launch
                                         merges; the keel's effective value is plan.json's (wharf
                                         apply --yard: no for --no-merge or an unattended layer)
    created: 2026-10-15
    mode: dnd                            optional: default | ask | dnd | yolo — the ship's mode
                                         (skipper-modes S1), written to plan.json by its first apply;
                                         `helm mode` rewrites it there, and plan.json is what is read
    steps:                              legacy `blocks:` is also read; never both
      - id: b6a-probes                   [a-z0-9][a-z0-9-]*, unique
        depends_on: []                   ids of earlier steps
        provider: orca                   orca | claude-code | shell
        agent: claude                    orca: claude | codex
        host: here                       here, or a host the repo lists in repos.json (a build Mac, a VM):
                                         an Orca step starts there with worker-start --on <host>,
                                         the Orca environment paired under that name (wharf-on-orca S3);
                                         where the repo's scope has a yard, a host some scope's yard
                                         is (the yard has no launcher on any other);
                                         `auto` (a claude-code step's): dispatch places it by berth
                                         (skipper-modes S6b: the scope's berths, slots, load)
        tier: worker                     worker | sr-worker | architect | sr-architect | main |
                                         principal-architect | principal-worker: a principal tier
                                         runs at its own model and effort (TIER_RUN) unless named
        model: sonnet                    passed through to Orca or dispatch
        effort: high                     low … max; on an Orca step only with a model (Orca's rule)
        done_when: {marker: "docs/x.md#B6a"}   one of marker, pr_merged, check, memo_answered, file
        timeout_seconds: 7200
        retries: 2                       0–2: B3's two; Orca's own breaker fires at three (R4)
        lines: 800                       optional: the step's expected code lines (the step rule,
                                         STEP_LINES below); `wharf check` warns past its top
      - id: d-runtime
        kind: decision                   a memo doc's items, compiled to one gated Task
        doc: docs/record/orchestration-orca-2026-10-15.md
        items: [D2, D3, D4]
        depends_on: [b6a-probes]
      - id: launch-b6
        depends_on: [b6a-probes]
        provider: shell
        command: "bin/autofinish-run <wt> --by chain"
        launch: autofinish               autofinish | finish
    ---
    ## b6a-probes
    Task: …  Tier: …  Why: …  Start here: …  Done means: …  Not this: …   (the handoff shape)

The front matter is YAML, read by PyYAML's safe loader (the repo's already: bin/skill-frontmatter,
CI) made strict: a key twice is refused, a date stays text, a YAML error names its line. Every `## ` heading in the body names a step (use `###` inside a brief);
an orca or claude-code step must have one, with the six handoff lines.

The digest (Q1, Bernstein's P3 behaviour): sha256 over the front matter as sorted JSON plus the
preamble and each section's text, whitespace at line ends ignored. `wharf check --accept` records
it in plan.json (state.json is the page's cache, rewritten by every render, so plan.json is where
it lasts); a later apply against a different digest is refused with the steps that changed. A
step's own digest names which. Python 3.9; PyYAML, as above.
"""
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional

try:   # bin/pickup's TOPIC_RE, one file for every reader (lib/topicname.py). Loaded by path from helm's sendlib,
    import topicname   # this module finds its lib/ appended, never first, so it shadows none of the loader's own
except ImportError:
    sys.path.append(str(Path(__file__).resolve().parent.parent / "lib"))
    import topicname

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
SEED_TOPIC_RE = topicname.TOPIC_RE   # a backup's name refused too: `pickup seeds` skips one by name alone
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ITEM_RE = re.compile(r"^D\d+$")   # bin/memo's parse finds D-items only: a Q2 could never resolve
MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\[\]-]*$")

PROVIDERS = ("orca", "claude-code", "shell")
AGENTS = ("claude", "codex")
HOST_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def repos_json():
    """The registry, through the core's one reader (C3), or None: the caller (bin/wharf, helm) has
    put the core on the path; a file loaded without it reads no registry."""
    try:
        import common
    except ImportError:
        return None
    return common.repos_json()


def repo_key(repo):
    """The registry key a blueprint's `repo:` names: the name itself, or an absolute path's place
    under the projects folder (common.PROJECTS, where every registry key is a folder); None for a path
    outside it or with no core."""
    if not repo.startswith("/"):
        return repo
    try:
        import common
        return Path(os.path.realpath(repo)).relative_to(os.path.realpath(str(common.PROJECTS))).as_posix()
    except (ImportError, ValueError):
        return None


def scope_yard_of(repo):
    """(key, scope, yard) of a blueprint's repo, through the core's registry reader: its registry
    key, the scope that holds it (or None) and that scope's yard (common.scope_yard: None for absent
    or null). (None, None, None) with no core."""
    try:
        import common
    except ImportError:
        return None, None, None
    key = repo_key(repo)
    scope = common.scope_of_key(key) if key else None
    return key, scope, common.scope_yard(scope) if scope else None


TIERS = ("worker", "sr-worker", "architect", "sr-architect", "main", "principal-architect", "principal-worker")
# A principal tier carries its own model and effort (docs/principal-tier-2026-10-26.md S5, D1-A): a step,
# a `helm send` or a dispatched brief that names the tier and no model runs at these, never at dispatch's
# opus/high, which would be the tier in name only. The other tiers keep the step's model or the
# launcher's default, as before. `max` only after a named miss, and never below `xhigh`.
TIER_RUN = {"principal-architect": ("fable", "xhigh"), "principal-worker": ("opus", "xhigh")}
PRINCIPAL_EFFORTS = ("xhigh", "max")
# A handoff brief's `Tier:` line, and the first tier word on it (longest first: sr-worker before worker)
# — read case-blind: `Tier: Principal-worker` is the tier, never a silent opus/high (the S5 landing review)
TIER_LINE_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?Tier(?:\*\*)?:(.*)$", re.M | re.I)
TIER_WORD_RE = re.compile(r"(?<![\w-])(%s)(?![\w-])" % "|".join(sorted(TIERS, key=len, reverse=True)))
# what brief_tier returns for a Tier: line that says "principal" but names no principal tier exactly
# ("principal worker", "Opus xhigh, principal"): a reader refuses it rather than run it at a default
TIER_UNCLEAR = "?"


def principal(t):
    """True for a principal tier name; False for anything else, a YAML list or map included."""
    return isinstance(t, str) and t in TIER_RUN


def principal_vendor_ok(t, cli, model, effort, neon_model=None):
    """Whether a vendor build may run principal tier T: only principal-worker, on Antigravity's Neon xhigh at xhigh or
    max (principal-draw: the builder coin's neon-xhigh arm); every other principal build runs Claude (run-vendor).
    NEON_MODEL is the model the role table gives that arm now (wharf-runs/models.json may retarget it), taken beside
    the shipped id."""
    return (t == "principal-worker" and cli == "antigravity" and model in ("gemini-4-neon-xhigh", neon_model)
            and effort in ("xhigh", "max"))


def principal_prompt(t, model, effort):
    """The build and fix turns' ask for a principal-worker vendor build's pre-mortem and Receipt, which /finish's
    principal step quotes (run-vendor); empty for any other tier."""
    if t != "principal-worker":
        return ""
    return ("This is a `principal-worker` build: include in your final response (above any closing hand-over line) "
            "a pre-mortem (assuming the change failed a week after it landed: the two or three likeliest reasons, each "
            "with the check that would catch it and whether you ran that check) and a Receipt (the model and effort "
            "requested — `%s` at `%s` — and observed, read from your own session or transcript records where you can "
            "read them, else `unknown`, never assumed, and the commit the check passed on; an edit after that commit "
            "makes the Receipt stale: say so). " % (model, effort))
EFFORTS = ("low", "medium", "high", "xhigh", "max")
DONE_WHEN = ("marker", "pr_merged", "check", "memo_answered", "file")
LAUNCH = ("autofinish", "finish")
MAX_RETRIES = 2
DEEP = 4   # Orca's guide: "prefer parallel waves over chains deeper than three or four steps" (F2)
# Legacy step window: `lines` is code + tests, excluding docs/data. Explicit pairs
# use size_split's units and advisory ceiling; shadow keeps this window in force.
# The step rule's size window, in expected code lines, tests included, docs and data not
# (docs/self-tuning-2026-10-26.md, "Granularity", S4): a step — a blueprint step, or a step of a Course
# doc's Action plan — is sized inside 300–999, merged below 300, split at 1,000 or more (`wharf check` warns on a
# blueprint block, and on a done or human Action plan step, only past 1,000, as it did before trim S4). This is the pin trim
# re-reads: trim S3's window PR is to target these numbers (trim reads nothing here yet), and a merge is
# the one thing that moves them. The architects' shared body states the same numbers as prose, and
# test_wharf.sh fails when the two disagree. (The review gate's LARGE is its own base number in its own unit:
# a diff at 1,500+ code or 4,000+ test inserted lines, scaled from 1,000, docs in code, reviews at xhigh.)
STEP_LINES = (300, 1000)   # (merge below; split past it for a block, at it for an Action plan step): warned by `wharf check` and `keel lint`, refused by `dispatch --ship` unless --size-why
# The handoff shape (docs/handoff/*.md): a brief Orca or dispatch is handed whole
BRIEF_LINES = ("Task", "Tier", "Why", "Start here", "Done means", "Not this")
BRIEF_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?(%s)(?:\*\*)?:" % "|".join(BRIEF_LINES), re.M)

TOP_KEYS = {"ship", "repo", "skipper", "manager", "created", "mode", "steps", "blocks", "merge", "sent_by"}
MERGE = {True: "yes", False: "no", "yes": "yes", "no": "no"}   # YAML 1.1 reads a bare yes/no as a bool
MODES = ("default", "ask", "dnd", "yolo")   # helmlib.MODES: the same four words (skipper-modes S1)
COMMON = {"id", "kind", "depends_on", "title"}
WORK = COMMON | {"provider", "agent", "host", "tier", "model", "effort", "done_when",
                 "timeout_seconds", "retries", "account", "yolo", "command", "launch", "branch", "owns", "live",
                 "lines", "test_lines", "doc_lines"}
# Accepted and ignored, so recorded and pinned blueprints still load unedited (an edit would change their digest).
RETIRED_WORK = {"physical"}
DECISION = COMMON | {"doc", "items", "options"}
# What each provider refuses outright (the rest of WORK is open to every provider)
# (Yolo is --dangerously-skip-permissions: stays off on Orca, Q3. An Orca worker's login is the
# account registry's pick, `account: auto` (docs/record/orca-accounts-2026-10-16.md), never the step's: a
# step that needs a named login is provider: claude-code with account. A shell step runs here: its
# start text has no route to another host.)
NOT_FOR = {"orca": {"command", "yolo", "account"},
           "claude-code": {"command", "yolo"},   # pickup seed takes no --yolo yet: refused, not dropped
           "shell": {"agent", "model", "effort", "tier", "account", "yolo", "host", "retries"}}   # a shell step runs once (wharf's ledger)


class BlueprintError(ValueError):
    """Every problem found, each one line, most with a line number."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


# ---------------------------------------------------------------------------- the front matter

def _yaml():
    """PyYAML's safe loader, made strict: a key twice is refused (PyYAML keeps the last silently),
    and a date stays the text it was written as. PyYAML is the repo's already: bin/skill-frontmatter
    reads skills with it, bootstrap.sh --check fails a Mac without it, CI pins it."""
    try:
        import yaml
    except ImportError:
        raise BlueprintError(["PyYAML is not installed for this python3 (bin/skill-frontmatter needs it too: pip install pyyaml)"])

    class Strict(yaml.SafeLoader):
        pass

    def mapping(loader, node, deep=False):
        seen = set()
        for k, _ in node.value:
            key = loader.construct_object(k, deep=deep)
            if isinstance(key, (list, dict)):
                raise yaml.constructor.ConstructorError(None, None, "a key that is a list or map", k.start_mark)
            if key in seen:
                raise yaml.constructor.ConstructorError(None, None, "key %s twice" % key, k.start_mark)
            seen.add(key)
        return loader.construct_mapping(node, deep)

    Strict.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
    Strict.add_constructor("tag:yaml.org,2002:timestamp", lambda loader, node: loader.construct_scalar(node))
    return yaml, Strict


def front_matter(text):
    """(the front matter as a dict, the body, the body's first line number)."""
    if not text.startswith("---\n"):
        raise BlueprintError(["line 1: a blueprint starts with a `---` front matter"])
    lines = text.split("\n")
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    if end is None:
        raise BlueprintError(["line 1: the front matter has no closing `---`"])
    yaml, Strict = _yaml()
    try:
        meta = yaml.load("\n".join(lines[1:end]), Loader=Strict)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        why = getattr(e, "problem", None) or str(e)
        raise BlueprintError(["%s%s" % ("line %d: " % (mark.line + 2) if mark else "", why)])   # the front matter starts on line 2
    if not isinstance(meta, dict):
        raise BlueprintError(["line 2: the front matter is a map of keys"])
    return meta, "\n".join(lines[end + 1:]), end + 2


# ---------------------------------------------------------------------------- sections

def _norm(text):
    return "\n".join(x.rstrip() for x in text.strip("\n").split("\n")).strip("\n")


def sections(body, first):
    """(preamble, {id: (line, text)}, problems): every `## ` heading outside a fence names a step."""
    pre, secs, problems = [], {}, []
    cur, fence = None, None
    for i, line in enumerate(body.split("\n")):
        n = first + i
        st = line.lstrip()
        if st.startswith(("```", "~~~")):
            mark = st[:3]
            fence = None if fence == mark else (fence or mark)
        if fence is None and line.startswith("## "):
            sid = line[3:].strip()
            if not ID_RE.match(sid):
                problems.append("line %d: `## %s` — every `## ` heading names a step (use ### inside a brief)" % (n, sid))
                sid = "?%d" % n
            elif sid in secs:
                problems.append("line %d: a second `## %s`" % (n, sid))
            cur = sid
            secs[cur] = (n, [])
            continue
        (secs[cur][1] if cur else pre).append(line)
    return _norm("\n".join(pre)), {k: (n, _norm("\n".join(v))) for k, (n, v) in secs.items()}, problems


# ---------------------------------------------------------------------------- the schema

def _str_list(v):
    return isinstance(v, list) and all(isinstance(x, str) and x for x in v)


def hosts_of(repo):
    """The hosts a step of REPO may name besides `here`, lower-cased, through the core's repo_host_policy (every
    scope that takes the repo walked; a missing `hosts` inherits the scope's berths, present lists only narrow):
    its order where the policy gives one, none where a confidential scope without berths keeps placement on the
    judging host alone, and None where the repo inherits the fleet (an open scope with no berths, or no scope at
    all) or repos.json can't be read: then any host-shaped name passes and the start's eligibility finds out. The
    fleet is never spelt here: its nodes live on the hosts ref, which a lint never fetches, and read as `hosts`
    alone a registry without the open repos' lists refused every step that names a host (scope-hosts-readers).
    No host literal here: a Linux VM joins by its name in the fleet and an Orca environment paired under it
    (rules: Hosts, 2026-10-17; docs/record/linux-vm-hosts-2026-10-17.md, the host model)."""
    try:
        import common
    except ImportError:
        return None
    reg, torn = common.read_registry(repos_json() or "/nonexistent/repos.json")
    if torn or not isinstance(reg, dict):
        return None
    order, deciding, _ = common.repo_host_policy(repo, reg)
    if order is None:
        return set() if deciding else None
    return {h.lower() for h in order if isinstance(h, str)}


def _yards():
    try:
        import common
    except ImportError:
        return {}
    return common.scope_yards()


def merge_of(meta):
    """The blueprint's own `merge:` as "yes" or "no", or None when it says nothing (the default, yes)."""
    return MERGE.get(meta.get("merge")) if "merge" in meta else None


def _check_step(s, i, problems, hosts=None, yards=None, yard_problems=None):
    where = "step %d" % (i + 1)
    if not isinstance(s, dict):
        problems.append("%s: a step is a map of keys" % where)
        return None
    sid = s.get("id")
    if not isinstance(sid, str) or not ID_RE.match(sid):
        problems.append("%s: id %r is not [a-z0-9][a-z0-9-]*" % (where, sid))
        sid = None
    else:
        where = "step %s" % sid
    kind = s.get("kind", "block")
    if kind == "step":
        kind = "block"
    deps = s.get("depends_on", [])
    if deps is None:
        deps = []
    if not _str_list(deps) and deps != []:
        problems.append("%s: depends_on is a list of step ids" % where)
        deps = []
    if kind == "decision":
        for k in sorted(set(s) - DECISION):
            problems.append("%s: %s is not a key of a decision step (%s)" % (where, k, ", ".join(sorted(DECISION))))
        if not isinstance(s.get("doc"), str) or not s["doc"].endswith(".md"):
            problems.append("%s: doc names the memo doc (a .md path in the repo)" % where)
        items = s.get("items")
        if not _str_list(items) or not items or not all(ITEM_RE.match(x) for x in items):
            problems.append("%s: items is a list like [D2, D3]" % where)
        if "options" in s and not _str_list(s["options"]):
            problems.append("%s: options is a list like [A, B, C]" % where)
        if "title" in s and not (isinstance(s["title"], str) and s["title"].strip()):
            problems.append("%s: title is a non-empty string" % where)
    elif kind == "block":
        for k in sorted(set(s) - WORK - RETIRED_WORK):
            problems.append("%s: %s is not a key of a step" % (where, k))
        p = s.get("provider")
        if p not in PROVIDERS:
            problems.append("%s: provider is one of %s" % (where, ", ".join(PROVIDERS)))
        else:
            for k in sorted(NOT_FOR[p] & set(s)):
                problems.append("%s: %s is not for %s steps" % (where, k, p))
        if p == "orca":
            if s.get("agent") not in AGENTS:
                problems.append("%s: an orca step names its agent: %s" % (where, " or ".join(AGENTS)))
            if "effort" in s and "model" not in s and not principal(s.get("tier")):   # a principal tier's is its model
                problems.append("%s: effort needs a model on an Orca step (Orca's rule)" % where)
        if p == "claude-code" and s.get("agent", "claude") != "claude":
            problems.append("%s: a claude-code step's agent is claude" % where)
        if p == "shell" and not (isinstance(s.get("command"), str) and s["command"].strip()):
            problems.append("%s: a shell step has a command" % where)
        h = s.get("host", "here")
        if h == "auto" and s.get("provider") != "claude-code":
            problems.append("%s: host auto is a claude-code step's (dispatch places it by berth); an Orca step names its host" % where)
        elif h not in ("here", "auto") and not (isinstance(h, str) and HOST_RE.match(h) and (hosts is None or h in hosts)):
            problems.append("%s: host is here or one the registry's host policy places the repo on (%s)"
                            % (where, (", ".join(sorted(hosts)) or "none: the registry's lists admit no host")
                               if hosts is not None else "unreadable"))
        elif h not in ("here", "auto") and yards is not None and h not in yards:
            # the yard's tick starts a step on its own host or on another yard's Orca, nowhere else
            # (skipper-resilience S2: a laptop-side pass for such a step is a later step's); `auto` is
            # berth's at the start, which from the yard picks only a host it reaches (skipper-modes S6b)
            (problems if yard_problems is None else yard_problems).append(
                "%s: host: %s has no launcher from the yard; run that step by hand or as a pickup" % (where, h))
        local = set(s.get("done_when") or {}) & {"file", "marker", "check"} if isinstance(s.get("done_when"), dict) else set()
        if h != "here" and local:
            # wharf reads these in the step's worktree on this Mac; a remote step's is on its host
            problems.append("%s: done_when's %s reads a worktree here; a step on %s ends by pr_merged or memo_answered"
                            % (where, "/".join(sorted(local)), h))
        for k, allowed in (("tier", TIERS), ("effort", EFFORTS), ("launch", LAUNCH)):
            if k in s and s[k] not in allowed:
                problems.append("%s: %s is one of %s" % (where, k, ", ".join(allowed)))
        if principal(s.get("tier")):
            # a principal tier is its model and effort: a step that names less runs the tier in name only
            tm, te = TIER_RUN[s["tier"]]
            if p == "claude-code" and ("model" in s or "effort" in s):
                # dispatch runs a claude-code step at its section's Tier: line alone: a model or effort here
                # would be shown and never run (refused, not dropped, as NOT_FOR's)
                problems.append("%s: a claude-code step runs tier %s at %s %s from its brief; name no model or effort"
                                % (where, s["tier"], tm, te))
            if s.get("agent", "claude") != "claude":
                problems.append("%s: tier %s runs on Claude; a %s step names another tier" % (where, s["tier"], s.get("agent")))
            if isinstance(s.get("model"), str) and tm not in s["model"].lower():
                problems.append("%s: tier %s runs on %s; model %s would run it elsewhere — name another tier"
                                % (where, s["tier"], tm, s["model"]))
            if "effort" in s and s["effort"] not in PRINCIPAL_EFFORTS:
                problems.append("%s: tier %s runs at %s (max only after a named miss); effort %s is below it"
                                % (where, s["tier"], te, s["effort"]))
        if "model" in s and not (isinstance(s["model"], str) and MODEL_RE.match(s["model"])):
            problems.append("%s: model %r is not a model name" % (where, s["model"]))
        for k in ("account", "branch", "title"):
            if k in s and not (isinstance(s[k], str) and s[k].strip()):
                problems.append("%s: %s is a non-empty string" % (where, k))
        if "branch" in s and isinstance(s["branch"], str) and not re.match(r"^claude/[a-z0-9-]+/\d{4}-\d{2}-\d{2}-[A-Za-z0-9._-]+$", s["branch"]):
            problems.append("%s: branch %r is not claude/<host>/<yyyy-mm-dd>-<topic>" % (where, s["branch"]))
        if "yolo" in s and not isinstance(s["yolo"], bool):
            problems.append("%s: yolo is true or false" % where)
        if "retries" in s and not (isinstance(s["retries"], int) and not isinstance(s["retries"], bool)
                                   and 0 <= s["retries"] <= MAX_RETRIES):
            problems.append("%s: retries is 0 to %d (B3's two; Orca's breaker fires at three)" % (where, MAX_RETRIES))
        if "timeout_seconds" in s and not (isinstance(s["timeout_seconds"], int) and not isinstance(s["timeout_seconds"], bool)
                                           and s["timeout_seconds"] > 0):
            problems.append("%s: timeout_seconds is a positive whole number" % where)
        if s.get("lines") is not None and not (isinstance(s["lines"], int) and not isinstance(s["lines"], bool) and s["lines"] >= 0):
            problems.append("%s: lines is the step's expected code lines, a whole number such as 1200 (no comma or ~)" % where)
        try:
            size_reader().estimate_pair(s)
        except ValueError as e:
            problems.append("%s: %s" % (where, e))
        dw = s.get("done_when")
        if dw is not None:
            if not (isinstance(dw, dict) and len(dw) == 1 and next(iter(dw)) in DONE_WHEN):
                problems.append("%s: done_when is one of {%s: …}" % (where, ": …} {".join(DONE_WHEN)))
            else:
                (k, v), = dw.items()
                if not (isinstance(v, str) and v.strip()) and not (k == "pr_merged" and v is True):
                    problems.append("%s: done_when's %s needs a value" % (where, k))
                elif k == "marker" and "#" not in v:
                    problems.append("%s: done_when's marker is <doc>#<item>" % where)
                elif k == "pr_merged" and p == "shell" and not s.get("branch"):
                    problems.append("%s: done_when's pr_merged on a shell step needs its branch:" % where)
            if p == "claude-code":
                # a seeded session ends by its own `helm report --status done`; Orca never completes its Task
                problems.append("%s: a claude-code step ends by its own launch, not a done_when" % where)
        if p == "claude-code" and sid and not SEED_TOPIC_RE.match(sid):
            problems.append("%s: a claude-code step's id is its seed topic: 3–40 of a-z, 0-9 and -, never ending as a backup's "
                            "name does (-raw, -prerebase, -pre-reset, -local-pre-reset, -stale-<sha>; bin/pickup)" % where)
        for k in ("owns", "live"):
            if k in s and not _str_list(s[k]):
                problems.append("%s: %s is a list of paths or systems" % (where, k))
    else:
        problems.append("%s: kind is step (the default) or decision" % where)
    return {"id": sid, "kind": kind, "deps": list(deps), "raw": s}


def waves(blocks):
    """[[ids]…]: each wave's steps depend only on earlier waves. Raises on a cycle."""
    steps = blocks  # positional and legacy keyword callers share this API
    left = {s["id"]: set(s["deps"]) for s in steps}
    order = [s["id"] for s in steps]
    out, done = [], set()
    while left:
        wave = [i for i in order if i in left and left[i] <= done]
        if not wave:
            raise BlueprintError(["a cycle in depends_on: %s" % ", ".join(i for i in order if i in left)])
        out.append(wave)
        done |= set(wave)
        for i in wave:
            left.pop(i)
    return out


def load(path, text=None, key=None, accepted=()):
    """The blueprint, validated: {path, meta, repo (the one it was read as), steps (file order), by_id, waves, preamble,
    sections, warnings, yard_warnings}. Raises BlueprintError with every problem found. `key`: the registry key
    its repo is read as, in place of `repo:` (a pinned ship's pin: the yard never resolves a caller's
    path). `accepted`: digests a plan has accepted — a ship already in flight under one of them has a
    `host:` the yard rule refuses only warned of (yard_warnings), since refusing it would stop a ship
    that was valid when it was laid; a new compile is refused as before."""
    path = Path(path)
    if text is None:
        text = path.read_text()
    meta, body, first = front_matter(text)
    problems, warnings = [], []
    for k in sorted(set(meta) - TOP_KEYS):
        problems.append("front matter: %s is not a blueprint key (%s)" % (k, ", ".join(sorted(TOP_KEYS))))
    name = meta.get("ship")
    if not isinstance(name, str) or not ID_RE.match(name):
        problems.append("front matter: ship names the ship it builds, [a-z0-9][a-z0-9-]*")
    if not isinstance(meta.get("repo"), str) or not meta["repo"].strip():
        problems.append("front matter: repo names the repo (a name under ~/projects, or an absolute path)")
    if not isinstance(meta.get("created"), str) or not DATE_RE.match(meta["created"]):
        problems.append("front matter: created is a date, yyyy-mm-dd")
    for k in ("skipper", "manager", "sent_by"):
        if k in meta and not (isinstance(meta[k], str) and meta[k].strip()):
            problems.append("front matter: %s is a non-empty string" % k)
    if "merge" in meta and not (isinstance(meta["merge"], (bool, str)) and meta["merge"] in MERGE):
        problems.append("front matter: merge is yes or no")
    if "mode" in meta and meta["mode"] not in MODES:
        problems.append("front matter: mode is one of %s" % ", ".join(MODES))
    if meta.get("skipper") and meta.get("manager"):
        problems.append("front matter: skipper or manager, not both (one is the other's old word)")
    m = re.match(r"^(\d{4}-\d{2}-\d{2})-(.+)\.md$", path.name)
    if m and isinstance(name, str) and m.group(2) != name:
        warnings.append("the file is named for %s, its ship is %s" % (m.group(2), name))
    if "steps" in meta and "blocks" in meta:
        problems.append("front matter: steps and blocks cannot both be present; use steps only")
    raw = meta.get("steps", meta.get("blocks"))
    if not isinstance(raw, list) or not raw:
        problems.append("front matter: steps is a non-empty list")
        raw = []
    steps, by_id = [], {}
    # a `host:` is checked against the yards only where the repo's scope has one: with no yard set
    # anywhere (before the overlay's S3) nothing is refused that was not before
    repo = key or (meta["repo"] if isinstance(meta.get("repo"), str) else None)
    yard = scope_yard_of(repo)[2] if repo else None
    yards = {v.strip().lower() for v in _yards().values() if isinstance(v, str) and v.strip()} if yard else None
    yard_problems = []
    for i, s in enumerate(raw):
        st = _check_step(s, i, problems, hosts_of(repo) if repo else None, yards, yard_problems)
        if not st or not st["id"]:
            continue
        if st["id"] in by_id:
            problems.append("step %s: a second step with this id" % st["id"])
            continue
        by_id[st["id"]] = st
        steps.append(st)
    for st in steps:
        for d in st["deps"]:
            if d == st["id"]:
                problems.append("step %s: depends on itself" % d)
            elif d not in by_id:
                problems.append("step %s: depends_on %s, which is no step" % (st["id"], d))
    for st in steps:
        # wharf fills <wt> with the one predecessor's worktree on this machine; a step on a host has
        # its worktree there, so a launch after only such steps would wait for ever (review 2026-10-18)
        if "<wt>" in str(st["raw"].get("command") or ""):
            deps = [by_id[d] for d in st["deps"] if d in by_id and by_id[d]["kind"] == "block"
                    and by_id[d]["raw"].get("provider") in ("orca", "claude-code")]
            far = [d["id"] for d in deps if d["raw"].get("host", "here") != "here"]
            if far and len(far) == len(deps):
                problems.append("step %s: <wt> is a worktree here; %s runs on %s, its worktree is there"
                                % (st["id"], far[0], by_id[far[0]]["raw"]["host"]))
    pre, secs, sp = sections(body, first)
    problems += sp
    for sid, (n, _) in secs.items():
        if sid in by_id or sid.startswith("?"):
            continue
        problems.append("line %d: `## %s` is a section for no step" % (n, sid))
    for st in steps:
        st["section"] = secs.get(st["id"], (None, ""))[1]
        st["line"] = secs.get(st["id"], (None, ""))[0]
        if st["kind"] == "block" and st["raw"].get("provider") in ("orca", "claude-code"):
            if st["id"] not in secs:
                problems.append("step %s: no `## %s` section — its brief is what the worker is handed" % (st["id"], st["id"]))
            else:
                have = set(BRIEF_RE.findall(st["section"]))
                missing = [x for x in BRIEF_LINES if x not in have]
                if missing:
                    problems.append("line %d: `## %s` lacks the handoff lines %s" % (st["line"], st["id"], ", ".join(missing)))
                # a principal tier in one place and not the other runs the tier in name only: dispatch reads a
                # claude-code run's from the section's Tier: line, wharf an Orca step's from its tier: key
                bt, kt = brief_tier(st["section"]), st["raw"].get("tier")
                if bt == TIER_UNCLEAR:
                    problems.append("line %d: `## %s` says principal on its Tier: line but names no principal tier "
                                    "exactly (%s)" % (st["line"], st["id"], ", ".join(TIER_RUN)))
                elif principal(bt) or principal(kt):
                    if kt and bt and bt != kt:
                        problems.append("line %d: `## %s` says Tier: %s, its step tier: %s — one tier, both places"
                                        % (st["line"], st["id"], bt, kt))
                    elif not kt and st["raw"].get("provider") == "orca":
                        problems.append("step %s: its section says Tier: %s; an Orca step runs at its tier: key — name tier: %s there"
                                        % (st["id"], bt, bt))
                    elif not bt and st["raw"].get("provider") == "claude-code":
                        problems.append("line %d: `## %s` names no tier on its Tier: line; dispatch runs a claude-code step at "
                                        "what that line says — name %s there" % (st["line"], st["id"], kt))
                # the builder rotation (trim S6): dispatch reads a claude-code step's size from its section's
                # Tier: line alone (brief_size, since sized-odds 2026-11-14), never from the step's tier: key, so the
                # two can disagree
                if st["raw"].get("provider") == "claude-code":
                    size = brief_size(st["section"])
                    if kt == "worker" and size != "gpt-mid":
                        warnings.append("line %d: `## %s` has tier: worker, but its Tier: line names neither worker nor Sonnet: "
                                        "dispatch reads the line, so the builder rotation %s — say worker there"
                                        % (st["line"], st["id"],
                                           ("draws for it as big (sr-worker's arms)" if size == "gpt-big"
                                            else "draws for it as %s" % size) if size else "never draws for it"))
                    elif (kt and kt != "worker" and not principal(kt) and size and size != "principal-worker"
                          and (kt != "sr-worker" or size != "gpt-big")):
                        # a principal-worker line under another step tier is "one tier, both places" above, never told to
                        # name the step's tier there (the landing review). A problem, not a warning: wharf passes dispatch no tier, so an sr-worker step over a mid
                        # line would draw Sonnet, another tier's any builder arm (coin-3in5's finish review, 2026-11-04)
                        problems.append("line %d: `## %s` has tier: %s, but its Tier: line reads as %s: dispatch reads the "
                                        "line, so the builder coin would draw %s for it — name %s there"
                                        % (st["line"], st["id"], kt, size,
                                           "Sonnet" if size == "gpt-mid" else "a builder arm", kt))
    w = []
    if not problems:
        try:
            w = waves(steps)
        except BlueprintError as e:
            problems += e.problems
    sections_text = {k: v[1] for k, v in secs.items()}
    yard_warnings = []
    if yard_problems:
        if not problems and accepted and digest({"meta": meta, "preamble": pre, "sections": sections_text}) in accepted:
            yard_warnings = yard_problems
        else:
            problems += yard_problems
    if problems:
        raise BlueprintError(problems)
    if len(w) > DEEP:
        warnings.append("%d waves deep; Orca's guide: \"prefer parallel waves over chains deeper than three or four steps\"" % len(w))
    work = [st for st in steps if st["kind"] == "block"]
    warnings += size_warnings([(st["id"], st["raw"].get("lines")) for st in work], "step")
    for st in work:
        # A pinned yard compile supplies its key; the sender's path may be inaccessible here.
        st["sizing"] = sizing(st["raw"], repo)
    if len(work) >= 2 and not chained(work, by_id):
        warnings.append("%d work steps and none waits on another (depends_on, directly or through a decision): "
                        "nothing orders their work — a chain names each step's predecessor in depends_on (the step rule: the "
                        "driver is a blueprint with depends_on); siblings meant to run in parallel may ignore this" % len(work))
    return {"path": str(path), "meta": meta, "repo": repo, "name": name, "steps": steps, "blocks": steps, "by_id": by_id, "waves": w,
            "preamble": pre, "sections": sections_text, "warnings": warnings, "yard_warnings": yard_warnings}


# ---------------------------------------------------------------------------- what a step compiles to

def _canon(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(blueprint):
    """sha256 over the sorted front matter, the preamble and each section's text (Q1)."""
    blob = _canon({"front": blueprint["meta"], "preamble": blueprint["preamble"], "sections": blueprint["sections"]})
    return hashlib.sha256(blob.encode()).hexdigest()


def step_digests(blueprint):
    # This hash label is part of the accepted digest, including every legacy plan's pin.
    return {s["id"]: hashlib.sha256(_canon({"block": s["raw"], "section": s["section"]}).encode()).hexdigest()
            for s in blueprint.get("steps", blueprint.get("blocks", []))}


def changes(old_blocks, new_blocks):
    """(added, changed, removed) step ids between two step-digest maps."""
    old, new = old_blocks or {}, new_blocks or {}
    return (sorted(set(new) - set(old)), sorted(k for k in new if k in old and new[k] != old[k]),
            sorted(set(old) - set(new)))


# What every builder is handed below its brief: the rules that needed a person on 2026-10-19 (a shim
# edited instead of its module, a suite the OS killed read as a failure, a report held back for a
# whole check, a question whose answer was in the brief). Fixed text, added by spec_of and not
# written into the file, so the digest — over the file's own text — never moves with it.
YARD_RULES = """### Yard rules

- Read a file's first lines on `main` before editing it. A source or exec shim's text lives in `~/projects/regatta`'s module: edit it there, in a regatta worktree, and name both branches in the report.
- A suite killed by the OS (exit 137 or 143, "Killed", low memory) is rerun alone, once. It is not a failure and not a question.
- Report done once the work is committed and the marker written, saying what of the check did not run: the launch's `/finish` runs it whole.
- A whole check runs through `{check} <worktree>`, never by hand: PR CI is the default; commit first. Use `run_in_background`, or under `CLAUDE_UNATTENDED` start `nohup … --out <dir> > <dir>.out 2>&1 &` in one call, then poll `<dir>/summary` until its last line starts `DONE`, `FAILED`, `INTERRUPTED`, `PENDING` or `REFUSED`. No whole suite runs on this machine, and nothing falls back to one: `PENDING` is no red — wait ten minutes and start the same line again with `--ci-wait 10 --ci-no-merge` (it joins the CI run already there; on `FAILED main moved`, the first line again without the two), up to six times, then leave the branch pushed and say the check is owed; `REFUSED` names what to do first. To look at one failing case, `--only <its one test file>`. An `UNRUN` command (exit 3, a script only this branch's local check line has) is run by its own Bash call.
- Never wait on the coordinator for anything the brief already answers."""

# The rules' earlier texts: a Task made under one is not drift (diff()). Added 2026-10-19
# with the bin/check rule (check-slots, the skipper's answer): yard-smooth's four rules.
YARD_RULES_PAST = (
    # until 2026-12-22 (checks-ci-only): the local slots and the fallback to them
    """### Yard rules

- Read a file's first lines on `main` before editing it. A source or exec shim's text lives in `~/projects/regatta`'s module: edit it there, in a regatta worktree, and name both branches in the report.
- A suite killed by the OS (exit 137 or 143, "Killed", low memory) is rerun alone, once. It is not a failure and not a question.
- Report done once the work is committed and the marker written, saying what of the check did not run: the launch's `/finish` runs it whole.
- A whole check runs through `{check} <worktree>`, never by hand: PR CI is the default; commit first. Use `run_in_background`, or under `CLAUDE_UNATTENDED` start `nohup … --out <dir> > <dir>.out 2>&1 &` in one call, then poll `<dir>/summary` until its last line starts `DONE`, `FAILED`, `INTERRUPTED` or `REFUSED`. CI's private-input commands run here without slots. `--local` or unavailable CI uses scoped local slots; a suite to rerun goes through `--only <script>`. An `UNRUN` command (exit 3, a script only this branch's local check line has) is run by its own Bash call.
- Never wait on the coordinator for anything the brief already answers.""",
    """### Yard rules

- Read a file's first lines on `main` before editing it. A source or exec shim's text lives in `~/projects/regatta`'s module: edit it there, in a regatta worktree, and name both branches in the report.
- A suite killed by the OS (exit 137 or 143, "Killed", low memory) is rerun alone, once. It is not a failure and not a question.
- Report done once the work is committed and the marker written, saying what of the check did not run: the launch's `/finish` runs it whole.
- Never wait on the coordinator for anything the brief already answers.""",
    """### Yard rules

- Read a file's first lines on `main` before editing it. A source or exec shim's text lives in `~/projects/regatta`'s module: edit it there, in a regatta worktree, and name both branches in the report.
- A suite killed by the OS (exit 137 or 143, "Killed", low memory) is rerun alone, once. It is not a failure and not a question.
- Report done once the work is committed and the marker written, saying what of the check did not run: the launch's `/finish` runs it whole.
- A whole check runs through `{check} <worktree>`, never by hand: with `run_in_background`, or under `CLAUDE_UNATTENDED` as `nohup … --out <dir> > <dir>.out 2>&1 &` in one call, then poll `<dir>/summary` until its last line starts `DONE`, `INTERRUPTED` or `REFUSED`. It waits for one of the Mac's two check slots; a suite to rerun goes through `--only <script>`; an `UNRUN` command (exit 3, a script only this branch's line has) is run by its own Bash call.
- Never wait on the coordinator for anything the brief already answers.""",
)


def _check_tool():
    """The whole-check tool a builder is told to run: this module's own through the core's tool()
    (the overlay's `bin/check` came first until B14b, 2026-10-23, which deleted it), written with
    `~` for the home as the rules always read."""
    home = str(Path.home())
    try:
        import common
        p = common.tool("check")
    except Exception:  # noqa: BLE001 — no core on the path: the module's own copy
        p = None
    p = str(p if p else Path(__file__).resolve().parent / "check")
    return "~" + p[len(home):] if p.startswith(home + "/") else p


def _past_rules():
    """YARD_RULES_PAST, plus the rules as a Task made before B14b holds them: filled in with the
    launcher folder's `check`, which _check_tool() named first until then. Without it every pending Task
    reads as spec drift and `wharf apply` re-specs whole plans (the B14b landing review)."""
    past = tuple(r.replace("{check}", _check_tool()) for r in YARD_RULES_PAST)
    try:
        import common
        if hasattr(common, "launcher_bin"):
            lb = common.launcher_bin()
        else:
            overlay = common.overlay_root()
            lb = overlay / "bin" if overlay else None
    except Exception:  # noqa: BLE001 — no core on the path: no launcher folder to have named
        lb = None
    if lb:
        home, p = str(Path.home()), str(Path(lb).expanduser() / "check")
        past += tuple(r.replace("{check}", "~" + p[len(home):] if p.startswith(home + "/") else p)
                      for r in (YARD_RULES,) + YARD_RULES_PAST)
    return past


def yard_rules():
    """YARD_RULES below, with the check tool's path filled in (a function: the path is looked up when
    a Task is made, never at import, where the core may not be on the path yet)."""
    return YARD_RULES.replace("{check}", _check_tool())


def spec_of(blueprint, st, rules=True):
    """The text an Orca Task carries as --spec: a step's section whole, the Yard rules below an orca
    or claude-code step's (rules=False: the spec as it was before 2026-10-19, which diff() still
    takes as unchanged); a decision's question first."""
    s = st["raw"]
    if st["kind"] == "decision":
        head = "decision: %s#%s" % (s["doc"], ", ".join(s["items"]))
        return head + ("\n\n" + st["section"] if st["section"] else "")
    if s.get("provider") == "shell":
        head = "shell: %s" % s["command"]
        return head + ("\n\n" + st["section"] if st["section"] else "")
    return st["section"] + ("\n\n" + yard_rules() if rules else "")


def remote_host(s, here):
    """The host a step runs on when that is not this machine, else None: `here` and this machine's
    own name (repos.json lists it too) are both local, as bin/harness's peers() never names itself."""
    h = s.get("host", "here")
    return None if h in ("here", "auto", here) else h   # auto: placed by dispatch's berth at the start, from here


def host_label(st, here):
    return remote_host(st["raw"], here) or here


def branch_of(blueprint, st, here):
    """claude/<host>/<created>-<id>, unless the step names its branch. A decision has none, nor a
    shell step unless it names one (a launch acts on its predecessor's branch), nor any step whose host word cannot
    be told (step_word). An Orca step's stand-in carries its host's mark: two ships may share the day and the id. A
    claude-code step's is the bare one its seed gets, and pickup refuses a topic open under any host."""
    if st["kind"] == "decision" or (st["raw"].get("provider") == "shell" and not st["raw"].get("branch")):
        return None
    if st["raw"].get("branch"):
        return st["raw"]["branch"]
    word = step_word(read_as(blueprint), host_label(st, here), own=st["raw"].get("provider") == "orca")
    return "claude/%s/%s-%s" % (word, blueprint["meta"]["created"], st["id"]) if word else None


def read_as(blueprint):
    """The repo a blueprint's branches are of: the one load() read it as (a pinned ship's pin, where `repo:` may be a path
    on the caller's Mac), else its `repo:`."""
    return blueprint.get("repo") or blueprint["meta"].get("repo")


def branches_of(blueprint, st, here):
    """Every name a branch of ST may go by, for a reader that finds one made before its host had a stand-in: branch_of's,
    and the same under each of the host's own words (the core's host_words). An Orca step's leave out the bare stand-in,
    which may be another host's: one it was seeded on, as claude-code, is known by the plan's record (wharf's step_names)."""
    br = branch_of(blueprint, st, here)
    if not br or st["raw"].get("branch"):
        return {br} - {None}
    host = host_label(st, here)
    if st["raw"].get("provider") == "orca":
        return {br, "claude/%s/%s" % (host, br.split("/", 2)[2])}
    try:
        import common
        words = common.host_words(common.PROJECTS / str(read_as(blueprint) or ""), host)
    except Exception:  # noqa: BLE001  # cq: broad-except no core on the path, or one from before the rule, as step_word's
        words = {host}
    return {br} | {"claude/%s/%s" % (w, br.split("/", 2)[2]) for w in words}


def stood_in(blueprint, st, name):
    """True when branch NAME is ST's under a stand-in: the word its host had may be another one after a registry edit, or
    none to be told, and the step goes on under the name it began on."""
    if st["raw"].get("branch"):
        return False
    try:
        import common
        standin = common.is_standin
    except Exception:  # noqa: BLE001  # cq: broad-except no core on the path, or one from before the rule, as step_word's
        return False
    m = re.fullmatch(r"claude/([^/]+)/(.+)", str(name or ""))
    return bool(m and m.group(2) == "%s-%s" % (blueprint["meta"]["created"], st["id"]) and standin(m.group(1)))


def kept_branch(blueprint, st, here, have):
    """The branch the plan records for ST, whose plan task is HAVE: an Orca step's worker's, else the one seeded, else the
    one the plan has already, under any name of branches_of, or with no word to be told; else branch_of's. A step under
    way keeps the name it is on, so what reads the plan by branch (a mode, a landing) still finds it."""
    br = branch_of(blueprint, st, here)
    if have.get("seeded_branch") and not (st["raw"].get("provider") == "orca" and have.get("orca_branch")):
        return have["seeded_branch"]
    if st["raw"].get("branch") or st["kind"] == "decision" or st["raw"].get("provider") == "shell":
        return br
    known = [b for b in (have.get("orca_branch"), have.get("branch")) if b]
    if not br:   # the scope registry does not read
        return known[0] if known else None
    names = branches_of(blueprint, st, here)
    if stood_in(blueprint, st, have.get("orca_branch")):   # begun under a word the registry gives no more
        names.add(have["orca_branch"])
    return next((b for b in known if b in names), have.get("seeded_branch") or br)


def shared_name(blueprint, st, here, have, name):
    """True when NAME is only the bare stand-in a seed of ST would get, and HAVE, the plan's task, records no seed or
    worker on it: every host named after a scope gives a step of that day and id the same name, so work found under it may
    be another host's."""
    if name in (have.get("seeded_branch"), have.get("orca_branch")) or not stood_in(blueprint, st, name):
        return False
    word = name.split("/")[1]
    return "-x" not in word and word != host_label(st, here)   # a marked word is one host's, and a machine may be called `node`


def step_word(repo, host, own=False):
    """HOST as a branch of REPO (a registry key or a path) may carry it: the core's host_word (with OWN its own_word),
    None where the scope registry does not read, or the core is older than the rule. HOST itself with no core on the
    path."""
    try:
        import common
    except Exception:  # noqa: BLE001  # cq: broad-except no core on the path, as owner_key's
        return host
    if not hasattr(common, "host_word"):
        return None
    try:
        return (common.own_word if own else common.host_word)(common.PROJECTS / str(repo or ""), host)
    except common.HostWordError:
        return None


def owner_key():
    """The doer a decision step names in the plan: the owner's lower-cased name (`regatta/owner`),
    `owner` where none is set; on the owner's Macs the string helm's readers already match."""
    try:
        import common
        return (common.OWNER_NAME or "").lower() or "owner"
    except Exception:  # noqa: BLE001 — no core on the path
        return "owner"


def plan_fields(blueprint, st, here, repo, have=None):
    """The plan.json task a step is (bin/helm task's keys): what the plan keeps that Orca has no slot for.
    A task names its step (`step`, helm-vocabulary D2 Revised: the step is the description, the
    task its execution) and its doer as `by` (D3-A; `owner` before rename S5).
    HAVE is the plan's task as it stands: its branch is kept_branch's, None while that is only a shared_name, as the plan's
    readers match a branch to its task by name.
    The `block` alias serves older API callers; helmlib.save_plan writes only `step`."""
    s = st["raw"]
    t = {"title": s.get("title") or st["id"], "ship": blueprint["name"], "step": st["id"], "block": st["id"], "repo": repo,
         "deps": list(st["deps"])}
    if st["kind"] == "decision":
        t.update(kind="human", by=owner_key(), provider="memo")
        return t
    br = kept_branch(blueprint, st, here, have or {})
    t.update(kind="session", provider=s["provider"], host=host_label(st, here),
             branch=None if shared_name(blueprint, st, here, have or {}, br) else br)
    for k in ("agent", "done_when", "owns", "live"):
        if s.get(k) is not None:
            t[k] = s[k]
    if s["provider"] == "orca" and "agent" not in t:
        t["agent"] = "claude"
    return t


def run_of(s):
    """(model, effort) a step runs at: its own, else its principal tier's (TIER_RUN), else None for
    the launcher's own default."""
    tm, te = TIER_RUN[s["tier"]] if principal(s.get("tier")) else (None, None)
    return s.get("model") or tm, s.get("effort") or te


def brief_tier(text):
    """The tier a handoff brief's first `Tier:` line names (one of TIERS), TIER_UNCLEAR when the line says
    "principal" without naming a principal tier exactly, or None: dispatch reads it to run a principal
    tier at TIER_RUN's model and effort."""
    m = TIER_LINE_RE.search(text or "")
    line = m.group(1).lower() if m else ""
    w = TIER_WORD_RE.search(line)
    t = w.group(1) if w else None
    if "principal" in line and not principal(t):
        return TIER_UNCLEAR
    return t


# The tiers whose run writes a design: its plan's steps are seeded once the doc lands, so such a run is told to write no
# brief for them, and run-vendor takes one it leaves off the branch (design_leftovers).
DESIGN_TIERS = ("architect", "sr-architect", "principal-architect")
# a design tier leading a Tier: line, or leading its first bracket (`Fable 5.1 high (sr-architect: …)`), never one that
# names an architect's earlier work (`(architect's design stands; build it)`, `(architect D3-A decided it; build)`)
DESIGN_LEAD_RE = re.compile(r"[\s*_`]*(?:[^(]*\(\s*[*_`]*)?(?:sr-|principal-)?architect(?![\w-]|['\u2019]|\s+d\d)")


def brief_design(text):
    """True when a handoff brief asks for a design: brief_tier reads one of DESIGN_TIERS and the word leads the line or
    its first bracket. A build's line that only mentions an architect further on is none."""
    m = TIER_LINE_RE.search(text or "")
    return brief_tier(text) in DESIGN_TIERS and bool(DESIGN_LEAD_RE.match(m.group(1).lower()))


def brief_specced(text):
    """True for a specced brief, the builder rotation's (S6 of docs/self-tuning-2026-10-26.md): its first Tier:
    line names `worker`, or Sonnet as its one model and no tier word; `sr-worker`, a principal tier, an unclear principal line and
    any other tier are not (brief_tier reads the tier word, longest first)."""
    t = brief_tier(text)
    m = TIER_LINE_RE.search(text or "")
    if t is not None:
        # `worker` beside another model (`Opus 5.5 high (worker)`) is no spec for Sonnet: today's choice stands
        return t == "worker" and not re.search(r"\b(opus|haiku|fable)\b", m.group(1) if m else "", re.I)
    # a word boundary, so the full id (`claude-sonnet-5-5`) reads as Sonnet too; and Sonnet the one model the line
    # names, so `Opus 5.5 high (not Sonnet)` or `Haiku, Sonnet if it fails` is not specced
    line = m.group(1) if m else ""
    return bool(re.search(r"\bsonnet\b", line, re.I) and not re.search(r"\b(opus|haiku|fable)\b", line, re.I))


# The plain-Opus line, whole: Opus (an optional version), an optional `high`, and an optional "per rule <name>" or
# "per the rules' tier table" tail — nothing else. An allowlist, not a list of words that keep a line out: a line
# that says anything more ("(hooks are gates; judgement is the work)", "(extra notes)", "x-high", another model)
# is the writer's choice and stays off the coin (the finish review, 2026-11-03: a denylist let sr-worker-in-all-
# but-the-word lines draw Sonnet). Probed on every Opus Tier: line of the briefs on all refs (2026-11-03): the three default forms, 132 lines, all match.
PLAIN_OPUS_RE = re.compile(r"^(?:claude-)?opus(?:[ -]\d{1,2}(?:[.-]\d{1,2})?)?(?:\s+`?high`?)?"
                           r"(?:\s*,\s*per\s+(?:rule\s+[\w.-]+|the\s+rules['’]?\s+tier\s+table))?\.?$", re.I)


def brief_plain_opus(text):
    """True for a plain-Opus brief: its first Tier: line is the rules' default written out and nothing more
    (`Tier: Opus 5.5 high`, `Tier: Opus 5.5 high, per rule …`; PLAIN_OPUS_RE), which dispatch runs at its own
    opus/high anyway. The builder rotation draws for it beside a specced brief (the owner, 2026-11-03: "widen to
    plain Opus"); any other line, a tier word, another model, another effort or a reason, stays out."""
    if brief_tier(text) is not None:
        return False
    m = TIER_LINE_RE.search(text or "")
    line = (m.group(1) if m else "").strip().strip("*").strip()
    return bool(PLAIN_OPUS_RE.match(line))


def brief_size(text):
    """The size the builder coin draws a brief by (buildercoin's gpt_size): gpt-big, gpt-mid, principal-worker or None.
    A principal-worker line draws its own 1:1 class; principal-architect and unclear principal lines stay None. A tier
    word decides alone: sr-worker is big, worker mid, and any other tier (architect, sr-architect, main, ...) keeps its
    Claude route even when it names a model. Only a line with no tier word is read by its model words (Opus or Sonnet)."""
    match = TIER_LINE_RE.search(text or "")
    line = match.group(1).lower() if match else ""
    tier = brief_tier(text or "")
    if tier == "principal-worker":
        return "principal-worker"
    if "principal" in line:
        return None
    if tier == "sr-worker":
        return "gpt-big"
    if tier == "worker":
        return "gpt-mid"
    if tier:
        return None
    if re.search(r"\bopus\b", line):
        return "gpt-big"
    if re.search(r"\bsonnet\b", line):
        return "gpt-mid"
    return None


def brief_rotates(text):
    """The builder rotation's class for a brief: "specced" (brief_specced), "plain" (brief_plain_opus), or None
    when the coin draws nothing for it. dispatch's tier_run reads this one function."""
    if brief_specced(text):
        return "specced"
    if brief_plain_opus(text):
        return "plain"
    return None


def describe(st):
    s = st["raw"]
    if st["kind"] == "decision":
        return "decision %s %s" % (s["doc"], ", ".join(s["items"]))
    bits = [s["provider"] + ("/" + s["agent"] if s.get("agent") else "")]
    if s.get("host", "here") != "here":
        bits.append("on " + s["host"])
    if s.get("tier"):
        bits.append(s["tier"])
    model, effort = run_of(s) if s["provider"] != "shell" else (None, None)
    if model:
        bits.append(model + ("·" + effort if effort else ""))
    elif effort:
        bits.append("effort " + effort)
    if s["provider"] == "shell":
        bits.append("`%s`" % s["command"])
    if s.get("done_when"):
        (k, v), = s["done_when"].items()
        bits.append("done when %s %s" % (k, v if v is not True else ""))
    extra = []
    if "retries" in s:
        extra.append("retries %d" % s["retries"])
    if "timeout_seconds" in s:
        t = s["timeout_seconds"]
        extra.append("timeout %s" % ("%dh" % (t // 3600) if t % 3600 == 0 else "%dm" % (t // 60) if t % 60 == 0 else "%ds" % t))
    if s.get("launch"):
        extra.append("launched by %s" % s["launch"])
    if s.get("lines") is not None:
        extra.append("%s lines expected" % format(s["lines"], ","))
    return " ".join(b.strip() for b in bits) + (" · " + ", ".join(extra) if extra else "")


# ---------------------------------------------------------------------------- the step rule's sizes

def size_reader():
    """Load the core's one classifier/ratios, including when loaded by path by a peer."""
    try:
        import size_split
        return size_split
    except ImportError:
        lib = str(Path(__file__).resolve().parent.parent / "lib")
        if lib not in sys.path:
            sys.path.append(lib)
        import core_path
        core_path.require()
    import size_split
    return size_split


BUNDLE_DEFAULT = "shadow"   # the `limits` file's declared default for wharf-runs/bundle-units


def bundle_limit(project=None):
    """Project dial read, no writes: own line, then *:, then the declared default (shadow, which never acts).
    An unreadable config or a malformed selected value is unknown (None) and keeps today's behaviour."""
    reader = size_reader()
    import common
    import limit_values
    entries, why = common.config_read_project("wharf-runs/bundle-units")
    if why:
        return None
    project = Path(common.repo_key(project or "*")).name.lower()
    return reader.bundle_value(limit_values.project_value(entries, project, BUNDLE_DEFAULT))


def sizing(fields, project=None):
    """A validated estimate plus advice; a legacy scalar never supplies a test count."""
    reader = size_reader()
    pair = reader.estimate_pair(fields)
    return dict(reader.bundle_advice(pair, bundle_limit(project)),
                source="estimate" if pair is not None else "legacy")


def plan_sizing(text, project=None, only=None):
    """Public per-step sizing records for planners/trim; no change to plan_steps' tuple API. ONLY (step ids) reads
    those rows alone, so a malformed sibling raises nothing."""
    records = [r for r in _plan_records(text) or [] if only is None or r["id"] in only]
    for r in records:
        if r["bad_warn"] and ("test_lines" in r["fields"] or "doc_lines" in r["fields"]):
            raise ValueError(r["bad_warn"])
    return [dict(id=r["id"], test_lines=r["fields"].get("test_lines"),
                 doc_lines=r["fields"].get("doc_lines"), sizing=sizing(r["fields"], project))
            for r in records]

# A Course doc's step (keel's STEP_RE and STEP_KIND_RE, the shape the architects' body teaches) and its
# `· lines: <n>` field, the step's expected code lines; keel reads after/gate/status and passes the rest by.
STEP_RE = re.compile(r"^\s*[-*]\s+\*\*(?P<id>S\d+)\s*[—–-]\s*(?P<what>.+?)\*\*(?P<rest>.*)$")
STEP_LINES_RE = re.compile(r"·\s*lines\s*:\s*([^·]*)")
PAIR_FIELD_RE = re.compile(r"·\s*(lines|test_lines|doc_lines)\s*:\s*([^·]*)")
STEP_KIND_RE = re.compile(r"·\s*(session|project|human)\b\s*([^·]*)")
STEP_STATUS_RE = re.compile(r"·\s*status\s*:\s*([^·]*)")
STEP_STATUS_SEG_RE = re.compile(r"·\s*status\s*:")   # keel's: the step's last field; what follows is its note
# keel's step_human_part (shipqueue's HUMAN_PART): a `| human (…)` column, bar `human (no|none|—)`, makes it a human step
STEP_HUMAN_PART_RE = re.compile(r"\|\s*human\b(?!\s*\(\s*(?:no|none|—|-|–)\s*\))")
STEP_DONE = ("done", "superseded")
PLAN_HEAD_RE = re.compile(r"^(#+)\s+(?:\d+(?:\.\d+)*\.?\s+)?[*_]*action plan\b", re.I)


def size_warnings(sized, what, check_missing=False, check_small=False, sole=None, split_at=False):
    """Warnings per (id, lines) against STEP_LINES = (300, 1000).
    Always warns when lines > STEP_LINES[1] (1,000), the bound `wharf check` has kept for a blueprint block;
    with split_at=True (a Course doc's Action plan step, whose window is 300–999) at 1,000 itself too. With check_missing=True, warns when lines is None;
    with check_small=True, warns when 0 < lines < STEP_LINES[0] (300) unless the plan has at most one
    code step (sole, defaulting to len(sized) <= 1). Entries at lines == 0 are never warned on."""
    lo, top = STEP_LINES
    if sole is None:
        sole = len(sized) <= 1
    out = []
    for i, n in sized:
        if n is None:
            if check_missing:
                out.append("%s %s: no expected code lines — add `lines: <n>` (%d–%d, or `lines: 0` for no code)"
                           % (what, i, lo, top - 1))
        elif n == 0:
            continue
        elif n > top or (split_at and n == top):
            # an Action plan step's window is 300–999, as its messages and the ship's refusal say: 1,000 is past it
            out.append("%s %s: %s expected code lines, past the step rule's %s — split it"
                       % (what, i, format(n, ","), format(top - 1 if split_at else top, ",")))
        elif check_small and not sole and n < lo:
            out.append("%s %s: %s expected code lines, under the step rule's %s — merge it with a neighbour"
                       % (what, i, format(n, ","), format(lo, ",")))
    return out


def chained(work, by_id):
    """True when some work step waits on another, directly or through a decision between them: a ship
    whose work steps all start at once (each after nothing, or after a decision alone) is no chain."""
    ids = {st["id"] for st in work}

    def reaches_work(sid, seen):
        for d in by_id[sid]["deps"]:
            if d in seen or d not in by_id:
                continue
            seen.add(d)
            if d in ids or reaches_work(d, seen):
                return True
        return False
    return any(reaches_work(st["id"], set()) for st in work)


def _lines_value(v):
    """A step's `lines:` text as a number: `800`, `~1,200`, `About 600`, `1,200+`, `900 (tests included)`; None
    for none given (`—`, empty); False for text that is no plain number (`1.2k`, `1 200`, `1,2000`, a range
    `700 to 1,400`, a sum `700 + 500`, `many`), which is warned of rather than read as its first digits."""
    v = v.replace("`", "").replace("*", "").strip()
    if v.lower() in ("", "—", "-", "–", "?", "none", "n/a", "tbd", "unknown"):
        return None
    m = re.match(r"^(?:~|about\s+|≈)?\s*(\d{1,3}(?:,\d{3})+|\d+)\+?(?:[,;]?\s+(?![.,+])[^\d]*)?$", v, re.I)
    return int(m.group(1).replace(",", "")) if m else False


def _plan_records(text):
    """Parsed Action plan steps in TEXT: list of dicts {id, what, lines, line, kind, bad_warn, done}, or None
    when TEXT has no Action plan heading."""
    try:
        import common   # the core's fence rule (CommonMark's, keel's), which bin/wharf has loaded
    except ImportError:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
        import core_path   # the core, as bin/wharf finds it; none: one line, exit 2
        core_path.require()
        import common
    lines = text.split("\n")
    fence = common.fenced(lines)
    head = lambda k: None if fence[k] else re.match(r"^(#{1,6})\s+(.*)$", lines[k].strip())
    start = next((k for k in range(len(lines)) if head(k) and PLAN_HEAD_RE.match(lines[k].strip())), None)
    if start is None:
        return None
    level = len(head(start).group(1))
    records = []
    for k in range(start + 1, len(lines)):
        if fence[k]:
            continue
        h = head(k)
        if (h and len(h.group(1)) <= level) or lines[k].strip() == "---":
            break
        m = STEP_RE.match(lines[k])
        if not m:
            continue
        rest = m.group("rest")
        km = STEP_KIND_RE.search(rest)
        kind = km.group(1) if km else None
        f = STEP_LINES_RE.search(rest)
        n = _lines_value(f.group(1)) if f else None
        bad_warn = None
        if n is False:
            bad_warn = "step %s (line %d): lines: %r is no plain number of code lines" % (m.group("id"), k + 1, f.group(1).strip())
            n = None
        # The pair is read from the step's fields alone: what follows `· status:` is its note (keel's step_card),
        # and a step without a pair keeps main's reading and its warning untouched.
        meta = STEP_STATUS_SEG_RE.split(rest, maxsplit=1)[0]
        fields = {"lines": n}
        names = []
        for name, value in PAIR_FIELD_RE.findall(meta):
            names.append(name)
            if name != "lines":
                value = value.strip()
                fields[name] = int(value) if re.fullmatch(r"[0-9]+", value) else value
        if "test_lines" in fields or "doc_lines" in fields:
            fm = STEP_LINES_RE.search(meta)
            value = fm.group(1).strip() if fm else None
            fields["lines"] = (int(value) if re.fullmatch(r"[0-9]+", value) else value) if value is not None else None
            dup = [x for x in ("lines", "test_lines", "doc_lines") if names.count(x) > 1]
            if dup:
                bad_warn = "step %s (line %d): duplicate %s" % (m.group("id"), k + 1, dup[0])
            else:
                try:
                    size_reader().estimate_pair(fields)
                except ValueError as e:
                    bad_warn = "step %s (line %d): %s" % (m.group("id"), k + 1, e)
        if kind in ("session", "project") and STEP_HUMAN_PART_RE.search(km.group(2)):
            kind = "human"   # a person's part beside the session's: shipqueue holds it as a human step, so no code step
        sts = STEP_STATUS_RE.findall(rest)
        low = sts[-1].strip().lower() if sts else ""
        done = any(low == w or low.startswith(w + " ") or low.startswith(w + " —") for w in STEP_DONE)
        records.append({"id": m.group("id"), "what": m.group("what").strip(), "lines": n, "line": k + 1,
                        "kind": kind, "bad_warn": bad_warn, "done": done, "fields": fields})
    return records


def _record_warnings(records, only_ids=None, count_ids=None, keyed=False):
    """Size warnings for parsed Action plan RECORDS: bad `lines:` text, unsized code steps, under-300 code
    steps (exempt when the plan has at most one code step), a code step at 1,000 or more, any other past 1,000. A code step is
    a `session` or `project` step with no human part, not `lines: 0`; a done or superseded step is judged
    only past 1,000, as before the rule had a floor (nothing is left to size). When ONLY_IDS is given,
    warnings are emitted only for those step ids while the sole-code-step count reads COUNT_IDS (or all
    RECORDS when COUNT_IDS is None). KEYED=True gives (key, warning) pairs, the key `<id>=<lines>` (`none` unsized,
    `bad` for a `lines:` that does not read), what a ship's --size-why records as the steps it let through."""
    count_pool = records if count_ids is None else [r for r in records if r["id"] in count_ids]
    code_count = sum(1 for r in count_pool if r["kind"] in ("session", "project") and r["lines"] != 0 and not r.get("done"))
    emit = records if only_ids is None else [r for r in records if r["id"] in only_ids]
    out = [("%s=bad" % r["id"], r["bad_warn"]) for r in emit if r["bad_warn"]]
    for r in emit:
        if r["bad_warn"]:
            continue
        key = "%s=%s" % (r["id"], "none" if r["lines"] is None else r["lines"])
        is_code = r["kind"] in ("session", "project") and r["lines"] != 0 and not r.get("done")
        if is_code:
            got = size_warnings([(r["id"], r["lines"])], "step",
                                check_missing=True, check_small=True, sole=code_count <= 1, split_at=True)
        else:
            # done, superseded and human steps keep main's bound, past 1,000 (the docstring above; the landing review)
            got = size_warnings([(r["id"], r["lines"])], "step")
        out.extend((key, w) for w in got)
    return out if keyed else [w for _, w in out]


def plan_steps(text):
    """The steps of a Course doc's Action plan, read as keel reads them (its action_plan and sections: the
    first heading that opens "Action plan", to the next heading of its level or higher or a `---`, fenced
    lines never steps): ([(id, what, lines or None, line number)], warnings), the warnings one per
    `lines:` that is no plain number, unsized or under-300 code step (a `session` or `project` step, not
    `human` and not `lines: 0`; a plan with one code step is exempt from the under-300 warning), and one
    per code step at 1,000 or more (any other step past 1,000). None when the doc has no Action plan."""
    records = _plan_records(text)
    if records is None:
        return None
    steps = [(r["id"], r["what"], r["lines"], r["line"]) for r in records]
    return steps, _record_warnings(records)


def plan_size_problems(text, only_ids=None, count_ids=None, keyed=False):
    """Size problems for Action plan steps in TEXT, restricted to step ids in ONLY_IDS when given
    (e.g. open steps for `dispatch --ship`), while counting open code steps for the sole-step exemption
    across COUNT_IDS (defaulting to the whole plan); KEYED as _record_warnings takes it."""
    records = _plan_records(text)
    if records is None:
        return []
    return _record_warnings(records, only_ids=only_ids, count_ids=count_ids, keyed=keyed)


# A ship's --size-why names the doc and the steps it let through, `<reason> [sized 1a2b3c4d: S1=1250 S3=none]` (the
# doc's tag, sized_tag, then _record_warnings' keys: the step and its `lines:` as read then), so a later plain re-ship of
# that doc borrows it for those very steps alone: a step held behind a D-item when the owner gave the reason, or one
# resized or added since, is refused as any other (the landing review: a borrowed reason had let through a 1,250-line
# step nobody was shown), and so is a step of another doc whose bare key matches by chance (a pinned branch's entry
# from another ship: the narrow round).
SIZED_RE = re.compile(r"\s*\[sized(?: ([0-9a-f]{8}))?:([^\]]*)\]\s*$")


def sized_tag(rel):
    """The doc's tag in a stamp: the first 8 hex of sha256 of its repo-relative path."""
    return hashlib.sha256((rel or "").encode("utf-8")).hexdigest()[:8]


def sized_keys(why, rel):
    """The step keys a recorded --size-why let through for the doc REL; an unstamped reason (a branch put's own), or
    one stamped for another doc or with no tag, lets none."""
    m = SIZED_RE.search(why or "")
    return set(m.group(2).split()) if m and m.group(1) == sized_tag(rel) else set()


def sized_stamp(why, keys, rel):
    """WHY with its stamp replaced by KEYS for the doc REL, the reason cut to keep the whole within --size-why's 2,000
    characters."""
    reason = SIZED_RE.sub("", why or "").strip()
    tail = (" [sized %s: %s]" % (sized_tag(rel), " ".join(sorted(keys)))) if keys else ""
    return reason[:2000 - len(tail)] + tail


def hold(row: dict, why: str) -> None:
    if row["state"] == "seed":
        row["state"], row["why"], row["branch"] = "held", why, None   # no planned name: nothing may wait on it
    elif row["state"] == "put":
        row["state"], row["why"] = "held", why
    elif row["why"] and why not in row["why"] and (row.get("stray") or row.get("far") and (
            row["state"] in ("queued", "live") or row.get("build_state") == "gone")):
        row["why"] += "; " + why   # an unanswered D is the owner's to see beside the seed that holds the topic, or a build's park
    elif not row["why"] and row["state"] != "done":
        row["why"] = why   # queued or live already: said, never undone


def branch_groups(rows: list) -> dict:
    """Group open rows backed by an existing branch (`branch` set, `state` not `done` or `seed`) in `holders` order."""
    groups = {}
    for row in rows:
        if row.get("branch") and row.get("state") not in ("done", "seed"):
            groups.setdefault(row["branch"], []).append(row)
    return groups


def branch_vertices(rows: list) -> list:
    """Partition ROWS into shared-branch groups (branch_groups) and singletons, in ROWS order."""
    groups = branch_groups(rows)
    vertices, seen = [], set()
    for row in rows:
        b = row.get("branch")
        if b and row.get("state") not in ("done", "seed"):
            if b not in seen:
                seen.add(b)
                vertices.append(groups[b])
        else:
            vertices.append([row])
    return vertices


def hold_group(group: list, why: str, unqueued: bool) -> None:
    """Hold every member of a shared-branch vertex: unqueued (`put`) groups hold all `put`/`queued` members
    atomically while preserving `branch`; queued/live groups and singletons use hold()."""
    for m in group:
        if unqueued and m["state"] in ("put", "queued"):
            m["state"], m["why"] = "held", why
        else:
            hold(m, why)


def propagate_group_hold(group: list, unqueued: bool) -> None:
    """Propagate an already-held owner (or held member of an unqueued group) onto remaining `put`/`queued` members."""
    leader = group[0]
    if unqueued:
        held_m = next((m for m in group if m["state"] == "held"), None)
        if held_m is not None:
            why = held_m["why"] or "built on %s's branch" % leader["id"]
            for m in group:
                if m["state"] in ("put", "queued"):
                    m["state"], m["why"] = "held", why
    elif leader["state"] == "held" and not leader.get("back_queued"):
        why = leader["why"] or "built on %s's branch" % leader["id"]
        for m in group[1:]:
            if m["state"] in ("put", "queued"):
                m["state"], m["why"] = "held", why


def dedup_branches(waits: list) -> list:
    """Unique non-empty branch names from a row's `waits` pairs, preserving order."""
    return list(dict.fromkeys(b for _, b in waits if b))


def siblings_of(rows: list, r: dict, groups: dict) -> list:
    """Synthetic siblings of R in cmd_queue that must be held if R ends held (never for `back_queued` rows)."""
    if r.get("back_queued"):
        return []
    if r["state"] == "put":
        return [m for m in groups.get(r.get("branch"), ()) if m is not r]
    return [m for m in rows if m is not r and m["state"] == "queued"
            and m.get("why") == "built on %s's branch" % r["id"]]


def hold_siblings(r: dict, sibs: list) -> None:
    """Propagate an owner's runtime hold onto its synthetic `put`/`queued` siblings."""
    if r["state"] == "held" and sibs:
        why = r["why"] or "built on %s's branch" % r["id"]
        for sib in sibs:
            if sib["state"] in ("put", "queued"):
                sib["state"], sib["why"] = "held", why


def _unqueued(group: list) -> bool:
    """A branch this run puts itself. A `back_queued` row is `put` for its build in another project alone: its branch here
    is on the queue."""
    return any(r.get("state") == "put" and not r.get("back_queued") for r in group)


def _pick_why(sid: str, picks: dict) -> str:
    if sid in picks["skip"]:
        return "--skip %s" % sid
    if picks["only"] is not None and sid not in picks["only"]:
        return "--only excludes %s" % sid
    return ""


def _pick_summary(excluded: list) -> str:
    skips = [r["id"] for r, w in excluded if w.startswith("--skip ")]
    onlys = [r["id"] for r, w in excluded if w.startswith("--only ")]
    parts = []
    if skips:
        parts.append("--skip %s" % ",".join(skips))
    if onlys:
        parts.append("--only excludes %s" % ",".join(onlys))
    return "; ".join(parts)


def _note_why(row: dict, note: str) -> None:
    if not row["why"]:
        row["why"] = note
    elif note not in row["why"]:
        row["why"] = "%s; %s" % (row["why"], note)


def apply_picks(rows: list, picks: dict) -> None:
    """Picks hold unstarted rows and hold unqueued (`put`) shared-branch groups atomically on full exclusion or split;
    queued and live work keeps running with an explanatory note."""
    groups = branch_groups(rows)
    grouped = {id(r) for g in groups.values() for r in g}
    for row in rows:
        if id(row) in grouped:
            continue
        why = _pick_why(row["id"], picks)
        if why:
            hold(row, why)
    for branch, group in groups.items():
        excluded = [(r, w) for r in group for w in (_pick_why(r["id"], picks),) if w]
        if not excluded:
            continue
        included = [r for r in group if not _pick_why(r["id"], picks)]
        if _unqueued(group):
            if included:
                why = "%s splits shared branch %s (includes %s, excludes %s)" % (
                    _pick_summary(excluded), branch, ", ".join(r["id"] for r in included),
                    ", ".join(r["id"] for r, _ in excluded))
                for r in group:
                    if r["state"] in ("put", "queued"):
                        r["state"], r["why"] = "held", why
                    else:
                        hold(r, why)
            else:
                for r, w in excluded:
                    if r["state"] in ("put", "queued"):
                        r["state"], r["why"] = "held", w
                    else:
                        hold(r, w)
        elif any(r["state"] in ("put", "queued", "live") for r in group):
            for r, w in excluded:
                if r["state"] not in ("queued", "live"):
                    hold(r, w)   # its build in another project alone: the branch here stays on the queue
            going = [r for r in group if r["state"] in ("queued", "live")]
            if included:
                note = "%s splits shared branch %s (includes %s, excludes %s; live work is never cancelled)" % (
                    _pick_summary(excluded), branch, ", ".join(r["id"] for r in included),
                    ", ".join(r["id"] for r, _ in excluded))
                for r in going:
                    _note_why(r, note)
            else:
                for r, w in excluded:
                    if r in going:
                        _note_why(r, "%s (live work is never cancelled)" % w)
        else:
            for r, w in excluded:
                hold(r, w)


def ship_sizes(text, rows, entries, rname, rel):
    """(the step rule's problems as (key, warning) pairs, the reason this ship recorded, ship_why's). The rule judges what this run puts
    alone (seed or put, including `"queued"` siblings of a `put` branch group, after the picks and the holds): never a step already queued or live, another project's (far_fit
    holds that row alone), a human one or one a pick leaves out; the one-code-step exemption counts every open code step in the plan (all non-done rows), so
    holding, queueing or excluding peers never exempts an under-300 step."""
    put_branches = {b for b, group in branch_groups(rows).items() if _unqueued(group)}
    only_ids = {r["id"] for r in rows if not r.get("project") and (
        r.get("state") in ("seed", "put")
        or (r.get("state") == "queued" and r.get("branch") in put_branches))}
    problems = plan_size_problems(
        text,
        only_ids=only_ids,
        count_ids={r["id"] for r in rows if r.get("state") != "done"},
        keyed=True,
    )
    return problems, ship_why(rows, entries, rname, rel)


def _ledger(e):
    return isinstance(e.get("job_id"), str) and bool(e["job_id"])


def entry_done(e):
    """True when queue entry E is over: a ledger job done (a cancel's included, state `done` or `ended` cancelled), or a
    plain entry ended. It holds no step of its branch: a cancelled step is not queued (its doc says whether it is held),
    and a re-run puts it again as dispatch's cancel line says (the build review's round 2)."""
    st = e.get("state")
    if _ledger(e):
        return st == "done" or (st == "ended" and e.get("outcome") == "cancelled")
    return st == "ended"


def entry_holds(e):
    """True when queue entry E holds its topic's key against another branch's put, as dispatch-queue's put reads it:
    the key is free on a plain entry ended or relayed, a ledger job done (or ended cancelled), and a ledger finish's
    tombstone; a relayed or parked ledger job holds it (`busy parked`). The build review's round 2: holds_no_step's
    wider set let a re-run put the race loser's seed beside a parked winner, refused at every run."""
    st = e.get("state")
    if not _ledger(e):
        return st not in ("ended", "relayed")
    if entry_done(e):
        return False
    return not (st == "ended" and e.get("kind") == "finish")


def _step_key(rname: str, topic: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", "%s--%s" % (rname, topic))


def _entry_repo_matches(e: dict, rname: str) -> bool:
    er = e.get("repo")
    return bool(er) and Path(str(er)).name == rname


def _entry_matches_step(e: dict, rname: str, topic: str) -> bool:
    key = _step_key(rname, topic)
    qid = e.get("qid")
    if e.get("repo"):
        if not _entry_repo_matches(e, rname):
            return False
        if e.get("topic") == topic or e.get("key") == key or (isinstance(qid, str) and qid.split(":", 1)[-1] == key):
            return True
        b = e.get("branch")
        return isinstance(b, str) and re.sub(r"^\d{4}-\d{2}-\d{2}-", "", b.rsplit("/", 1)[-1]) == topic
    return e.get("key") == key or (isinstance(qid, str) and qid.split(":", 1)[-1] == key)


def _key_held(entries: list, rname: str, topic: str, branch: str) -> bool:
    """True when an entry holds TOPIC's key for BRANCH, or names no branch at all."""
    return any(entry_holds(e) and _entry_matches_step(e, rname, topic) and e.get("branch") in (None, "", branch)
               for e in entries)


def ship_why(rows, entries, rname, rel):
    """The --size-why this ship recorded, or "", read back from its live
    entries: a step's run ends with a plain `dispatch --ship DOC`, which would be refused over the very steps the
    owner's --size-why let through. Only an entry whose branch this plan proved one of its rows' counts (a step's build
    in another project too): another doc of the same slug (a redesign under a new date) never lends its reason, while a
    pinned or elsewhere-discovered branch with another topic still lends its own. Every carrier's stamp counts
    (sized_stamp joins them on the first carrier's reason); what it lets through is cmd_queue's to judge, step by step."""
    own = {(rname, r["branch"]) for r in rows if r.get("branch") and (r.get("state") in ("queued", "live", "put") or r.get("project"))}
    own |= {(r["project"], r["build"]) for r in rows if r.get("project") and r.get("build_state") != "unproved"}
    whys = [str(e["size_why"]) for e in entries if (Path(str(e.get("repo") or "")).name, e.get("branch")) in own
            and str(e.get("size_why") or "").strip()]
    return sized_stamp(whys[0], set().union(*(sized_keys(w, rel) for w in whys)), rel) if whys else ""


def needs(row: dict) -> list:
    """What ROW waits on, its own `waits` first: its build in another project may wait on more, for a step it shares that
    build with (resolve_waits)."""
    return [*row["waits"], *(w for w in row.get("build_waits", ()) if w not in row["waits"])]


def build_site(row: dict) -> Optional[tuple]:
    """The build in another project ROW's step is part of, (project, branch), else None."""
    return (row["project"], row["build"]) if row.get("project") and row.get("build") and row["state"] != "done" else None


def carry_holds(rows: list, vertices: list, to_put: tuple) -> None:
    """resolve_waits' last pass: a step held after its build was judged (its size, say, or a skip under a return already
    queued) holds each step whose put would send that build, then their branch siblings and whatever waits on them, until
    no more is held. TO_PUT: the build states a ship puts. Queued and live work is left as it is."""
    before = None
    while before != (now := [r["state"] for r in rows]):
        before = now
        for group in vertices:
            for row in group:
                site = build_site(row) if row.get("build_state") in to_put else None
                mate = next((r for r in rows if site and r["state"] == "held" and build_site(r) == site), None)
                gone = next((r["id"] for i, _ in needs(row) for r in rows if r["id"] == i and r["state"] == "held"), None)
                if row["state"] in ("seed", "put") and (mate or gone):
                    hold(row, "its build is %s's too, held: %s" % (mate["id"], mate["why"]) if mate else "waits on %s, held" % gone)
            propagate_group_hold(group, _unqueued(group))


def topo(rows: list) -> list:
    """A ship's ROWS in the order of dependence, by what each needs, with shared-branch owners before
    their synthetic siblings and any row waiting on a member ordered after its owner."""
    groups = branch_groups(rows)
    owner = {m["id"]: g[0]["id"] for g in groups.values() for m in g}
    all_ids = {x["id"] for x in rows}

    def deps(r: dict) -> set:
        rid = r["id"]
        my_lead = owner.get(rid, rid)
        need = set()
        for i, _ in needs(r):
            if i not in all_ids:
                continue
            target_lead = owner.get(i, i)
            if target_lead != my_lead:
                need.add(target_lead)
                need.add(i)
        if my_lead != rid:
            need.add(my_lead)
        return need

    done, out = set(), []
    while len(out) < len(rows):
        moved = False
        for r in rows:
            if r["id"] in done:
                continue
            if all(d in done for d in deps(r)):
                done.add(r["id"])
                out.append(r)
                moved = True
        if not moved:   # plan() holds a cycle; never loop on one
            out += [r for r in rows if r["id"] not in done]
            break
    return out


def plan_lines(path, steps, warnings, sizes=()):
    """`wharf check <doc>`'s print: one line per step with its size, then plan_steps' warnings."""
    sized = [s for s in steps if s[2] is not None]
    out = ["doc %s — %d steps in its Action plan, %d with expected code lines" % (path, len(steps), len(sized))]
    width = max([len(s[0]) for s in steps] or [2])
    for sid, what, lines, _ in steps:
        out.append("  %-*s  %s  %s" % (width, sid, ("%s lines" % format(lines, ",")) if lines is not None else "no size",
                                       what if len(what) <= 70 else what[:69] + "…"))
    out += ["warning: %s" % w for w in warnings]
    for row in sizes:
        s = row["sizing"]
        out.append("  %s estimate: code=%s tests=%s units=%s ceiling=%s advice=%s shadow=%s"
                   % (row["id"], s["code"], s["tests"], s["units"], s["ceiling"], s["advice"], json.dumps(s["shadow"], sort_keys=True)))
    return out


def graph_lines(blueprint, here):
    meta = blueprint["meta"]
    who = meta.get("skipper") or meta.get("manager")
    out = ["ship %s — repo %s%s, created %s" % (blueprint["name"], meta["repo"],
                                                  ", skipper %s" % who if who else "", meta["created"]),
           "digest %s · %d steps in %d waves" % (digest(blueprint)[:12], len(blueprint["steps"]), len(blueprint["waves"]))]
    width = max(len(s["id"]) for s in blueprint["steps"])
    for i, wave in enumerate(blueprint["waves"], 1):
        out.append("wave %d" % i)
        for sid in wave:
            st = blueprint["by_id"][sid]
            br = branch_of(blueprint, st, here)
            out.append("  %-*s  %s%s" % (width, sid, describe(st), ("  ← " + ", ".join(st["deps"])) if st["deps"] else ""))
            if br:
                out.append("  %-*s  %s" % (width, "", br))
    for w in blueprint["warnings"]:
        out.append("warning: %s" % w)
    return out


def as_json(blueprint, here):
    return {"ship": blueprint["name"], "path": blueprint["path"], "meta": {k: v for k, v in blueprint["meta"].items() if k not in ("steps", "blocks")},
            "digest": digest(blueprint), "step_digests": step_digests(blueprint), "waves": blueprint["waves"],
            "warnings": blueprint["warnings"],
            "steps": [dict(st["raw"], id=st["id"], kind="step" if st["kind"] == "block" else st["kind"], depends_on=st["deps"],
                           branch=branch_of(blueprint, st, here), section_line=st["line"], sizing=st.get("sizing")) for st in blueprint["steps"]]}


# ---------------------------------------------------------------------------- the diff (Q2's drift)

def _deps_of(task):
    d = task.get("deps")
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except ValueError:
            d = []
    return list(d or [])


def _worker_view(rows):
    """{task id: [dispatch rows]} from `worker-list --run`."""
    out = {}
    for r in rows or []:
        out.setdefault(r.get("taskId"), []).append(r)
    return out


def _live(row):
    proj = row.get("projection") or {}
    verdict = str((proj.get("liveness") or {}).get("verdict") or "").lower()
    disp = str(row.get("dispatchStatus") or "").lower()
    return verdict != "exited" and disp not in ("completed", "succeeded", "failed", "canceled", "cancelled", "stopped")


def _succeeded(row):
    proj = row.get("projection") or {}
    return str(proj.get("outcome") or "").lower() == "succeeded" or str(row.get("dispatchStatus") or "").lower() in ("completed", "succeeded")


def diff(blueprint, here, plan_tasks, orca, answered=None, ended=None, cancelled=(), repo=None):
    """{"orca": rows, "plan": rows}, each row (action, step or None, detail) — Q2's drift, nothing called.

    plan_tasks  plan.json's tasks (id → dict)
    orca        None (no Run recorded: every step is created) or {"run", "tasks", "gates", "workers"}
                as Orca's CLI returned them
    answered    doc, items → (all answered?, the answers text) — the memo doc's word, for a gate
    ended       step id → True when the plan says it is done or launched (a branch launched)
    cancelled   Task ids a re-spec failed on purpose: never a step's again, never an orphan

    Orca's actions: create, gate, resolve, start, stalled, complete, changed, failed, orphan, refuse,
    ok; the plan's: add, update, record, orphan, ok."""
    # Independently installed peers may pass a blueprint dict made before load() added its alias.
    steps = blueprint.get("steps", blueprint.get("blocks", []))
    rows = []
    tasks = (orca or {}).get("tasks") or []
    by_title = {}
    for t in tasks:
        if t.get("id") not in cancelled:
            by_title.setdefault(t.get("task_title"), []).append(t)
    by_tid = {t.get("id"): t for t in tasks}
    gates = {}
    for g in (orca or {}).get("gates") or []:
        gates.setdefault(g.get("task_id"), []).append(g)
    workers = _worker_view((orca or {}).get("workers"))
    mapped = {}
    for st in steps:
        rec = (plan_tasks.get(st["id"]) or {}).get("orca_task")
        hit = by_tid.get(rec) if rec and rec not in cancelled else None
        if not hit and by_title.get(st["id"]):
            # a re-spec cancels a Task and creates it again under the same title: the live one wins,
            # whatever order task-list returns them in
            same = by_title[st["id"]]
            hit = ([t for t in same if str(t.get("status") or "").lower() not in ("cancelled", "canceled", "failed")]
                   or same)[-1]
        if hit:
            mapped[st["id"]] = hit
    used = {t.get("id") for t in mapped.values()}
    # every Task carrying a step's title is that step's, the cancelled ones included: none is an orphan
    used |= {t.get("id") for sid in mapped for t in by_title.get(sid) or []}
    used |= set(cancelled)
    created = set()
    for wave in blueprint["waves"]:
        for sid in wave:
            st = blueprint["by_id"][sid]
            s = st["raw"]
            t = mapped.get(sid)
            if t is None:
                after = [d for d in st["deps"]]
                rows.append(("create", sid, "task-create --task-title %s%s" % (sid, (" --deps " + ",".join(after)) if after else "")))
                created.add(sid)
                if st["kind"] == "decision":
                    rows.append(("gate", sid, "gate-create on its task: %s#%s" % (s["doc"], ", ".join(s["items"]))))
                elif not after:
                    rows.append(("start", sid, "ready once created: " + _start_text(blueprint, st, here)))
                continue
            status = str(t.get("status") or "").lower()
            want_deps = sorted(mapped[d].get("id") if d in mapped else "<%s>" % d for d in st["deps"])
            drift = []
            # a Task created before the Yard rules rode in the spec is not re-specced for them
            if (t.get("spec") or "") not in (spec_of(blueprint, st), spec_of(blueprint, st, rules=False)) + tuple(
                    st["section"] + "\n\n" + r for r in _past_rules()):
                drift.append("spec")
            if sorted(_deps_of(t)) != want_deps:
                drift.append("deps")
            if drift and ended and ended(st["id"]):
                # the plan has it ended: re-speccing would only re-create done work, and the same pass's
                # `complete` would then find no Task (a crash on task-update --id None, 2026-11-27)
                drift = []
            if drift:
                how = ("re-spec: fail it cancelled, create it again" if status in ("pending", "ready", "blocked")
                       else "a card: a dispatched worker's spec is never edited" if status == "dispatched"
                       else "a card: it already ended")
                rows.append(("changed", sid, "%s differ from %s (%s) — %s" % (" and ".join(drift), t.get("id"), status, how)))
            if st["kind"] == "decision":
                gs = gates.get(t.get("id")) or []
                pending = [g for g in gs if str(g.get("status")).lower() == "pending"]
                if not gs:
                    rows.append(("gate", sid, "no gate on %s: gate-create %s#%s" % (t.get("id"), s["doc"], ", ".join(s["items"]))))
                elif pending:
                    ok, text = answered(s["doc"], s["items"]) if answered else (False, None)
                    gid = pending[0].get("id")
                    if ok:
                        rows.append(("resolve", sid, "gate %s: answered (%s) — gate-resolve, then task-update completed" % (gid, text)))
                    elif text:
                        # the doc or an item is missing: a gate that can never resolve is not "ok"
                        rows.append(("refuse", sid, "gate %s cannot resolve: %s" % (gid, text)))
                    else:
                        rows.append(("ok", sid, "gate %s waits on %s#%s" % (gid, s["doc"], ", ".join(s["items"]))))
                elif status != "completed":
                    rows.append(("complete", sid, "gate resolved, %s is %s: task-update completed" % (t.get("id"), status)))
                else:
                    rows.append(("ok", sid, "%s completed" % t.get("id")))
                continue
            ds = workers.get(t.get("id")) or []
            live = [d for d in ds if _live(d)]
            if ended and ended(sid) and status != "completed":
                rows.append(("complete", sid, "the plan has it ended, %s is %s: task-update completed" % (t.get("id"), status)))
            elif status == "ready" and not live:
                rows.append(("start", sid, _start_text(blueprint, st, here)))
            elif status == "dispatched" and ds and not live and not any(_succeeded(d) for d in ds):
                rows.append(("stalled", sid, "dispatch %s exited with no worker_done (S1: the tick's)" % ds[0].get("dispatchId")))
            elif status == "failed":
                rows.append(("failed", sid, "%s failed%s" % (t.get("id"), (": " + str(t.get("result"))) if t.get("result") else "")))
            else:
                rows.append(("ok", sid, "%s %s%s" % (t.get("id"), status, (", dispatch %s live" % live[0].get("dispatchId")) if live else "")))
    for t in tasks:
        if t.get("id") not in used:
            rows.append(("orphan", None, "Orca task %s (%s, %s) is in the Run but no step of the file" % (
                t.get("id"), t.get("task_title"), t.get("status"))))
    # the plan's side: the tasks plan.json would hold
    orca_rows, rows = rows, []
    # a pinned ship's tasks carry its pin's repo key (wharf's ship_repo), not a `repo:` path
    repo = repo or blueprint["meta"]["repo"]
    for st in steps:
        have = plan_tasks.get(st["id"])
        want = plan_fields(blueprint, st, here, repo, have)
        want.pop("block", None)  # compatibility alias, never a persisted field
        t = mapped.get(st["id"])
        if have is None:
            rows.append(("add", st["id"], "plan task %s (%s)%s" % (st["id"], want.get("provider"),
                                                                   (", orca_task %s (found by its title)" % t.get("id")) if t is not None else "")))
            continue
        # a task written before rename S5 has no `step` (its id is the step's) and says `owner`, not `by`
        have = dict(have, step=have.get("step", have.get("block")) or st["id"], by=have.get("by") or have.get("owner"))
        diffs = sorted(k for k, v in want.items() if have.get(k) != v)
        if diffs:
            rows.append(("update", st["id"], "plan task fields differ: %s" % ", ".join(diffs)))
        else:
            rows.append(("ok", st["id"], "plan task as the file says"))
        if t is not None and have.get("orca_task") != t.get("id"):
            rows.append(("record", st["id"], "orca_task %s (found by its title)" % t.get("id")))
    for name, have in sorted(plan_tasks.items()):
        if have.get("ship") == blueprint["name"] and name not in blueprint["by_id"]:
            rows.append(("orphan", name, "plan task of this ship, no step of the file"))
    return {"orca": orca_rows, "plan": rows}


def _account_text(account):
    """A start row's login: a label carries the reason dispatch requires of a named login; auto names none."""
    if not account:
        return ""
    return " --account %s" % account + ("" if account in ("auto", "bound") else ' --account-why "blueprint: the step names its login"')


def _start_text(blueprint, st, here):
    s = st["raw"]
    br = branch_of(blueprint, st, here) or "<no branch: the scope registry does not read>"
    if s["provider"] == "orca":
        model, effort = run_of(s)
        mm = (" --model %s" % model if model else "") + (" --effort %s" % effort if effort and model else "")
        on = " --on %s" % remote_host(s, here) if remote_host(s, here) else ""
        return "worker-start --task <%s>%s --agent %s%s on %s (the worktree: B6a's pick, --base-branch main)" % (
            st["id"], on, s.get("agent", "claude"), mm, br)
    if s["provider"] == "claude-code":
        on = remote_host(s, here) or ("auto" if s.get("host") == "auto" else None)
        # a named host is where the step must run (dispatch-queue S12: --on would only prefer it); auto is berth's pick.
        # The reason id `blueprint` holds the pin where the host declares it in wharf-runs/pin-reasons; elsewhere dispatch
        # demotes it to --on and says so (pin-needs-reason's review-1, finding 7)
        return "dispatch %s%s%s%s" % (br, (" --on auto" if on == "auto" else ' --pin %s --why "blueprint: the step names %s"' % (on, on)) if on else "",
                                      _account_text(s.get("account")), " --yolo" if s.get("yolo") else "")
    return "sh -c %s, then task-update completed|failed" % json.dumps(s["command"])


# Compatibility with independently installed peers using the earlier vocabulary.
BLOCK_LINES = STEP_LINES
_check_block = _check_step
block_digests = step_digests
