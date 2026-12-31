#!/usr/bin/env python3
"""shipqueue — a Course doc's whole ship on the fleet queue at once: `dispatch --ship` (ship-queue, 2026-11-24; the
owner: "I want all steps of the ship to be queued when we start the build").

    shipqueue.py queue DOC [--repo DIR] [--dry-run] [--json] [--size-why TEXT] [--dispatch PATH] [--pickup PATH]
        Owner picks: --step SN=BRANCH, --skip SN[,SN], --only SN[,SN], or --clear-picks alone.
        Typed picks require attendance except in --dry-run. Kept picks live on refs/ship-picks/*;
        their fetched object is the exact lease for an orphan replacement commit, including an empty clear.
        Every step of DOC's Action plan, read as origin/<main> holds it, that is neither done nor superseded and has
        no branch or queue entry already: a seed branch (`pickup seed`'s road) whose brief points at the doc's step,
        put on the queue (`dispatch <branch>`) waiting on the branches of the steps its `after:` names that are not
        done (the brief's `After:` line, which dispatch reads as --after: the claim waits until each has landed, and
        the run merges origin/<main> first). A step's branch is also found by its own commits past origin/<main>
        (`messages_naming`: `… (<slug> S<n>)`, `build(s) S<n> of <doc>`, backup copies folded to their owning branch);
        a step whose `elsewhere` briefs or commits name more than one distinct branch is held naming them until
        settled (ship-steps S1, 2026-12-07). A step whose seed branch exists with no queue entry is put again, so a
        second run repairs a first one cut short and queues nothing twice. --dry-run prints the plan only: step,
        branch, what it waits on. It fetches origin's main and claude/* refs, and landed.py may keep a proof, but it
        seeds and queues nothing. Each put is `dispatch --queue-only`: a topic another branch's entry holds (two
        hosts' runs seeding one step at once) is refused and its row held, never a one-shot. Each seed bases on origin/<main> as fetched (`pickup seed --base-origin`), whatever
        local <main> lags, and writes no `Routed:` line in the doc (`--no-route`: keel's gate still runs), so two
        steps' seeds never conflict over it.
    shipqueue.py carry DOCFILE SN
        The carry notes for step SN, one a line: each `carry:` sub-bullet under its entry in DOCFILE's Action plan,
        then each file <doc's folder>/<stem>/carry/SN-from-S<m>.md (one file per writer, so two steps built side by
        side never conflict over the doc).
    shipqueue.py note WORKTREE BRIEFFILE [--vendor]
        The paragraph a ship step's run is given (dispatch's prompt; --vendor: run-vendor's, without the re-run of
        --ship a vendor's sandbox may not make); exit 3 when the brief has no `Ship:` line.
        A brief whose `Ship:` line spells its doc `R:<path>` (a step built in another project) is given the doc itself,
        whole, as R's origin/<main> holds it now (shipforeign.py), which the run cannot reach: exit 8, the reason
        printed, when that did not read here (another host or try may), 9 when no retry mends it. No such note is a
        reason not to start the run. So with one that has a `Built in: F:<branch>` line (the return of such a step, in the
        doc's own repo): it is given the carry files that build left on F's origin/<main>, and the stamp to make.
    shipqueue.py step BRIEFFILE [--built]
        `<doc> <Sn>` from a brief's `Ship:` line (--built: the word of its `Built in:` line, "" for an empty one, which
        makes it a return); exit 3 when it has none, 1 when the brief does not read.
    shipqueue.py fired WORKTREE BRIEFFILE
        The brief's text with its Tier: line taken from the step's session as WORKTREE's doc reads it at fire (dispatch's
        tier_run reads it), so a later step whose tier an earlier one raised runs at it; exit 3 when it cannot (no Ship:
        line, a doc or step that does not read): the brief as written decides.
    shipqueue.py waits WORKTREE BRIEFFILE
        At fire: exit 6, naming them, when a step of the same doc the step's after: names is stamped neither done nor
        superseded in WORKTREE's doc (a predecessor whose branch landed part done), and dispatch refuses the run for
        good; 0 when none is; 3 when it cannot read (no Ship: line, a doc or step that does not read); any other exit
        could not tell, and the run starts. The steps the branch builds are judged as one, as `queue` finds a step's branch: a
        wait between two of them is none, and each open one's other waits count. Where that cannot be told (a failed fetch,
        an unreadable picks store) this step's own waits decide: 6 with the cause in brackets after them, else 8. For a
        `R:<path>` doc the step and its predecessors are judged on R's
        origin/<main>, `keel held` in R's clone too, with note's 8 and 9, and nothing but 0 starts the run.
    shipqueue.py next-guard REPO REF TOPIC [--ship "DOC SN BRANCH"] [--started BLOB]
        Exit 0 with the line dispatch --next prints when the branch is a ship's step (the run's own
        DISPATCH_SHIP_DOC, counted only when its BRANCH is REF's, or the oldest `Ship:` line in a TOPIC brief at its
        `-raw` backup, which preparation keeps, or at REF: the seed's) and its newest brief at REF is a brief for a later step (or none):
        its later steps wait on the queue already, so --next schedules nothing. Exit 3 for any other branch, for a
        fix round (build-review park's, or a stopped landing's), for the step's own seed brief (a restart:
        `/pickup --fresh`), and for a continuation, a brief whose Steps: names this step alone that is not the one
        the run started from (BLOB, the run's DISPATCH_BRIEF; with none, a brief with no Ship: line), all of which
        --next dispatches as before; exit 4 when it cannot tell; exit 5 (dispatch refuses) for a continuation with no
        Ship: line, whose fresh run would start with no ship context, and for the rest of a return with no `Built in:`
        line, whose run would build the step here. The brief this run started from (BLOB, compared
        with the newest brief's stored blob) read again is no restart: exit 0. A branch no ship marks (a plain chain)
        exits 0 too, nothing scheduled, when its newest brief's Steps: names a step that a ship seed not landed builds
        (here or on origin), whatever that seed's After: line waits on (ship-queue's fix round).

Held, never queued: a step with a person's part (kind `human`, or a `| human (…)` beside its session: keel's
step_human_part), any step that is not a session's (kind `project`, or no kind: keel's own reading), a step whose queue entry names its topic but whose branch is no proved step of this doc, one whose `after:` names an unanswered D, a step of another doc that is
not done, a token that does not read, a step not started whose status is neither (wip, blocked) and names no
branch, and every step after a held one. A branch found for a step (its status names one, or a
`claude/*/<date>-<slug>-s<n>` ref here or on origin whose brief names this doc's step) is that step's, the branch
its topic's queue entry names first where that one names the step too (a second host's seed that lost the race is
never put again; an open seed of the topic whose brief does not name the step holds it, until --step says it is the
step's): landed
(landed.py) reads as done where its status is not started or blank (a wip, blocked or unreadable one is held), a queue entry of that branch as queued, a seed (here and on origin) with no entry is put again with its
waits, and one with work of its own is live — its dependents wait on it.

A step built in another project F is two branches (docs/ship-other-project-redo-2026-12-21.md): its build, seeded and put in
F's clone, waiting on its predecessors' branches here, and its return, the step's row, seeded here with a `Built in:` line
and waiting on that build alone. The rules above give the return's state; settle_far reads the build beside it (states.md
there), far_fit holds one outside the step-size rule or whose build's note is too long, and queue_far seeds and puts both.

Python 3.9, stdlib; the core and keel through their files.
"""
import datetime
import hashlib
import json
import os
import posixpath
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Iterable, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # cq: path-load the sibling landed.py and blueprintlib.py readers
import blueprintlib  # noqa: E402
import landed  # noqa: E402
import shipforeign  # noqa: E402
try:   # lib/siderefs.py, found as blueprintlib finds topicname: lib/ appended, never first
    import siderefs
except ImportError:
    sys.path.append(str(HERE.parent / "lib"))
    import siderefs

git, MUST_ANSWER = shipforeign.git, shipforeign.MUST_ANSWER
top_of = shipforeign.top_of
sized_keys, sized_stamp = blueprintlib.sized_keys, blueprintlib.sized_stamp
_left_behind, closing, show = shipforeign.left_behind, shipforeign.closing, shipforeign.show
carry_files, carry_lines, carry_at = shipforeign.carry_files, shipforeign.carry_lines, shipforeign.carry_at
tips_of, STEP_LINE = shipforeign.tips_of, shipforeign.STEP_LINE
plan_lines, carry_notes, own_lines = shipforeign.plan_lines, shipforeign.carry_notes, shipforeign.own_lines
replaces, SHIP_REPLACES_ENV = shipforeign.replaces, shipforeign.SHIP_REPLACES_ENV
ship_sizes, ship_why, topo = blueprintlib.ship_sizes, blueprintlib.ship_why, blueprintlib.topo
branch_groups, hold, apply_picks = blueprintlib.branch_groups, blueprintlib.hold, blueprintlib.apply_picks
branch_vertices, hold_group = blueprintlib.branch_vertices, blueprintlib.hold_group
propagate_group_hold, dedup_branches = blueprintlib.propagate_group_hold, blueprintlib.dedup_branches
siblings_of, hold_siblings = blueprintlib.siblings_of, blueprintlib.hold_siblings
doc_cands, doc_in, status_branches = shipforeign.doc_cands, shipforeign.doc_in, shipforeign.status_branches
brief_text, projects_of, project_of = shipforeign.brief_text, shipforeign.projects_of, shipforeign.project_of
entry_done, entry_holds, _key_held = blueprintlib.entry_done, blueprintlib.entry_holds, blueprintlib._key_held
_entry_repo_matches, _entry_matches_step = blueprintlib._entry_repo_matches, blueprintlib._entry_matches_step

KEEL = Path(os.environ.get("SHIP_KEEL") or HERE.parent.parent / "keel" / "bin" / "keel")
TOPIC_MAX = 40   # pickup's TOPIC_RE: 3–40 characters of a-z, 0-9 and -
STEM_RE = re.compile(r"^(?P<slug>.+?)-\d{4}-\d{2}-\d{2}$")
SHIP_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?Ship(?:\*\*)?:(?:\*\*)?\s*`?(?P<doc>[^\s`]+)`?\s+(?P<step>S\d+)\b", re.M)
BUILT_RE = re.compile(r"^[ \t]*(?:[-*][ \t]+)?(?:\*\*)?Built in(?:\*\*)?:(?:\*\*)?[ \t]*`?(?P<word>[^\s`]*)`?(?P<rest>.*)$", re.M)
AFTER_RE = re.compile(r"^(?:(?P<doc>[\w-]+)\s+)?(?P<id>[SDG])(?P<n>\d+)$")   # keel_derive's after: reading
KEEL_STEP_CMD_RE = re.compile(r"\bkeel\s+step\s+`?(?P<doc>[^\s`<>]+\.md)`?\s+(?P<id>S\d+)\b")   # keel's, kept identical
# keel's step_human_part, as written there (test_ship.sh holds the two copies together)
HUMAN_PART = re.compile(r"\|\s*human\b(?!\s*\(\s*(?:no|none|—|-|–)\s*\))")
DONE = ("done", "superseded")
CLEAR_HINT = ("--clear-picks, which resets every pick and at once queues each step they held (preview it with --dry-run; "
              "mark a step that must wait `blocked` in the doc first)")
# a backup copy of a branch, folded to its owning branch in brief and commit discovery (stacked suffixes stripped too):
# `-raw` (finish's), `-raw2`, `-stale-<sha>` (autofinish-run's), `-local-pre-reset`, `-local-pre-reset-2`
BACKUP_RE = re.compile(r"(?:-(?:raw\d*|stale-[0-9a-f]{6,40}|local-pre-reset(?:-\d+)?))+$")
NEXT_SHIP, NEXT_NOT, NEXT_UNKNOWN, NEXT_REFUSE = 0, 3, 4, 5
PICKS_IDENTITY = {"GIT_AUTHOR_NAME": "regatta ship picks", "GIT_AUTHOR_EMAIL": "picks@regatta.invalid",
                  "GIT_COMMITTER_NAME": "regatta ship picks", "GIT_COMMITTER_EMAIL": "picks@regatta.invalid"}


def _git_in(repo, text, *args, timeout=60, extra=None):
    """git with TEXT on stdin and landed's sanitized environment (EXTRA set after it); timeout answers 124, OSError
    125."""
    env = dict(landed._git_env(), **(extra or {}))
    try:
        return subprocess.run(["git", "-C", str(repo)] + list(args), input=text, capture_output=True, text=True,
                              errors="replace", timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "timeout")
    except OSError as x:
        return subprocess.CompletedProcess(args, 125, "", str(x))


class Stop(Exception):
    pass


class Rejected(Stop):
    """keel ran and refused the doc's own text: every host reads it alike."""


def unattended():
    """dispatch-queue's session_unattended: a run with no person behind it."""
    return bool(os.environ.get("REGATTA_UNATTENDED") or os.environ.get("CLAUDE_UNATTENDED"))


def picks_refused():
    return unattended() or bool(os.environ.get("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS")
                                or os.environ.get("AUTOFINISH_CALLER_UNATTENDED"))


def legacy_picks_name(rel):
    return re.sub(r"[^A-Za-z0-9_-]", "-", rel)


def picks_name(rel):
    return legacy_picks_name(rel)[:96] + "-" + hashlib.sha256(rel.encode("utf-8")).hexdigest()


def empty_picks():
    return {"step": {}, "skip": [], "only": None}


def dispatch_branch(branch):
    """The queue and predecessor readers accept bare claude/* branches with the same grammar."""
    return isinstance(branch, str) and landed.after_word(branch) == ("", branch)


def pick_branch_exists(repo, branch):
    # Git's branch rules reject raw refs beginning with a dash before dispatch receives them as arguments.
    if not dispatch_branch(branch) or git(repo, "check-ref-format", "--branch", branch).returncode:
        return False
    return any(git(repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}").returncode == 0
               for ref in ("refs/heads/" + branch, "refs/remotes/origin/" + branch))


def picks_tip(repo, ref):
    r = git(repo, "for-each-ref", "--format=%(refname) %(objectname)", ref)
    if r.returncode or "ignoring broken ref" in r.stderr:
        raise Stop("could not read %s: %s" % (ref, r.stderr.strip()))
    return next((line.split()[1] for line in r.stdout.splitlines() if line.split()[0] == ref), "")


# A stored pin no branch here answers to, by the name it was read as: write_picks puts the pin back as it was stored,
# never as that name, which is no branch.
_UNRESOLVED = {}


def neutral_pin(value):
    """True for a stored pin in the host-free form: {branch: "claude/host/<rest>", key: branch_key of the real one}."""
    return (isinstance(value, dict) and set(value) == {"branch", "key"} and dispatch_branch(value["branch"])
            and value["branch"].startswith("claude/host/") and isinstance(value["key"], str)
            and bool(re.fullmatch(r"[0-9a-f]{64}", value["key"])))


def stored_pin(branch, free):
    """BRANCH, a pin as read_picks names it, in the form the store takes: one no ref here answered goes back as it was
    stored, any other host-free where FREE."""
    if branch in _UNRESOLVED or not free:
        return _UNRESOLVED.get(branch, branch)
    return {"branch": "claude/host/" + branch.removeprefix("claude/").split("/", 1)[-1], "key": siderefs.branch_key(branch)}


def picks_map(repo):
    """This clone's {key: branch} of the host-free pins it wrote: it still names a pinned branch whose refs are gone.
    OSError where git names no folder for it."""
    r = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if r.returncode or not r.stdout.strip():
        raise OSError("git named no common dir: %s" % r.stderr.strip()[:200])
    return Path(r.stdout.strip()) / "claude" / "ship-picks.json"


def map_pins(repo, branches):
    """Add BRANCHES, pinned host-free, to the clone's map. A map that cannot be written stops nothing: the refs answer
    too."""
    try:
        path = picks_map(repo)
        try:
            kept = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):   # none yet, or one that does not read: written afresh
            kept = {}
        new = dict(kept if isinstance(kept, dict) else {}, **{siderefs.branch_key(b): b for b in branches})
        tmp = path.with_name(".%s.%d.tmp" % (path.name, os.getpid()))
        path.parent.mkdir(exist_ok=True)
        try:
            tmp.write_text(json.dumps(new, sort_keys=True) + "\n", encoding="utf-8")
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    except OSError as e:
        print("ship picks: this clone's map of pinned branches was not written (%s)" % e, file=sys.stderr)


def pin_names(repo):
    """(every claude/* branch name this clone knows, why its refs did not all list or ""): its landing proofs and launched lines (a landed branch's refs may all
    be gone), its own ship-picks map, then its live and archived refs."""
    bm = landed.branches_mod()
    try:
        launched = [bm.parse_launched(line)[0] for line in bm.launched_lines(repo)] if bm else []
    except ValueError:   # a file that is not UTF-8: the other sources still answer
        launched = []
    try:
        proved = landed.proofs(repo)
    except RecursionError:   # damage nested past parsing; it reads any other damage as no proofs itself
        proved = {}
    names = {b for b in [*proved, *launched] if dispatch_branch(b)}
    try:
        kept = json.loads(picks_map(repo).read_text(encoding="utf-8"))
        names |= {b for b in kept.values() if dispatch_branch(b)}
    except (OSError, ValueError, AttributeError, RecursionError):   # none yet, or one that does not read: the refs still answer
        pass
    r = git(repo, "for-each-ref", "--format=%(refname)", "refs/heads/claude", "refs/remotes/origin/claude",
            "refs/archive/claude", "refs/archive/origin/claude")
    unread = r.stderr.strip()[:200] or "git failed" if r.returncode or "ignoring broken ref" in r.stderr else ""
    return names | {re.sub(r"^refs/(?:heads|remotes/origin|archive/origin|archive)/", "", ref) for ref in r.stdout.splitlines()}, unread


def pins_by_name(repo, step, clear=False):
    """STEP, a store's {step id: pin}, with each host-free pin as the branch its key is of. A pin of a branch this
    clone does not know reads as its `claude/host/<rest>`, which this clone holds no branch of, so its step is held as a gone branch's
    is; a name already taken (a real branch's, a plain pin's, or another unknown pin's) gets the key's head after it. Where
    the refs did not all list, a key nothing else answers is no "gone": Stop, but on CLEAR the reset goes on, and
    pin_conflicts meets a running entry by key."""
    if not any(neutral_pin(v) for v in step.values()):
        return dict(step)
    names, unread = pin_names(repo)
    names |= {v for v in step.values() if dispatch_branch(v)}
    by_key, out = {siderefs.branch_key(n): n for n in names}, {}
    if unread and not clear and any(neutral_pin(v) and v["key"] not in by_key for v in step.values()):
        raise Stop("could not list the claude/* refs, so no ship pick can be matched to its branch: %s" % unread)
    for sid, pin in step.items():
        if neutral_pin(pin) and pin["key"] in by_key:
            pin = by_key[pin["key"]]
        elif neutral_pin(pin):
            name = pin["branch"]
            if name in names or _UNRESOLVED.get(name, pin) != pin:
                name += "-" + pin["key"][:12]
            _UNRESOLVED[name] = pin
            pin = name
        out[sid] = pin
    return out


def valid_picks(picks):
    """True when a store's payload is one this module writes: every pin dispatchable, skip and only lists of ids."""
    if not isinstance(picks, dict) or set(picks) != {"step", "skip", "only"} or not isinstance(picks["step"], dict):
        return False
    only = picks["only"]
    return (all(dispatch_branch(v) or neutral_pin(v) for v in picks["step"].values())
            and isinstance(picks["skip"], list) and all(isinstance(x, str) for x in picks["skip"])
            and (only is None or (isinstance(only, list) and bool(only) and all(isinstance(x, str) for x in only))))


def readable_pins(picks):
    """The step pins a payload still names, whatever else in it fails validation: one unsupported pin or a bad skip
    list never hides that another step's pinned branch may be running (clear's conflict check reads these)."""
    step = picks.get("step") if isinstance(picks, dict) else None
    return {k: v for k, v in step.items() if isinstance(v, str) and v or neutral_pin(v)} if isinstance(step, dict) else {}


def read_picks(repo, rel, clear=False):
    """Keep readable previous pins even on clear; lease only this document's destination, never a legacy ref."""
    remote = git(repo, "remote", "get-url", "origin").returncode == 0
    prefix = "refs/ship-picks%s/" % ("-origin" if remote else "")
    ref = prefix + picks_name(rel)
    sha = picks_tip(repo, ref)
    source = sha
    if not sha:
        legacy = prefix + legacy_picks_name(rel)
        source = picks_tip(repo, legacy)
        if source and not clear:
            raise Stop("%s has ambiguous legacy document identity: give this document its own empty store with %s. "
                       "The legacy ref is left untouched" % (legacy, CLEAR_HINT))
    if not source:
        return empty_picks(), sha, remote
    kind = git(repo, "cat-file", "-t", source)
    data = git(repo, "show", "%s:picks.json" % source)
    try:
        picks = json.loads(data.stdout) if data.returncode == 0 else None
    except ValueError:
        picks = None
    if kind.returncode or kind.stdout.strip() != "commit" or not valid_picks(picks):
        if not clear:
            raise Stop("%s is unreadable or not a picks commit: replace it with %s" % (ref, CLEAR_HINT))
        picks = dict(empty_picks(), step=readable_pins(picks))
    return dict(picks, step=pins_by_name(repo, picks["step"], clear)), sha, remote


def merge_picks(kept, steps, pins=(), skip=(), only=None):
    """Typed pins replace individual pins, skip adds ids, and a typed only replaces the kept selection."""
    picks = {"step": dict(kept["step"]), "skip": list(kept["skip"]), "only": kept["only"]}
    for pin in pins:
        sid, sep, branch = pin.partition("=")
        if not sep or not branch:
            raise Stop("--step takes SN=BRANCH")
        picks["step"][sid] = branch
    picks["skip"] = sorted(set(picks["skip"]) | {sid for value in skip for sid in value.split(",")})
    if only is not None:
        picks["only"] = sorted({sid for value in only for sid in value.split(",")})
    ids = set(picks["step"]) | set(picks["skip"]) | set(picks["only"] or [])
    bad = ids - {s["id"] for s in steps}
    typed = {pin.partition("=")[0] for pin in pins} | {sid for value in [*skip, *(only or [])] for sid in value.split(",")}
    if bad & typed or picks["only"] == []:
        raise Stop("unknown step ids or empty --only: %s" % ", ".join(sorted(bad & typed)))
    if bad:
        raise Stop("the stored picks name %s, which the doc no longer has: use %s" % (", ".join(sorted(bad)), CLEAR_HINT))
    return picks


def write_picks(repo, rel, picks, sha, remote):
    """An orphan commit and an exact lease; normal hooks judge every origin write."""
    if not all(dispatch_branch(branch) for branch in picks["step"].values()):
        raise Stop("pins must use the dispatch/dependency claude/* branch grammar")
    def checked(result, push=False):
        if result.returncode:
            err = result.stderr.strip()
            why = ("origin's picks moved since this plan read them: plan again" if "stale info" in err else
                   "refresh stale hooks with repos --hooks, then plan again" if push else "nothing was pushed")
            raise Stop("could not write ship picks: %s; %s" % (err[-400:], why))
        return result.stdout.strip()

    free = siderefs.neutral()
    stored = dict(picks, step={sid: stored_pin(b, free) for sid, b in picks["step"].items()})
    for sid, pin in stored["step"].items():
        if isinstance(pin, dict) and not neutral_pin(pin):   # `host` may be longer than the name it stands for
            raise Stop("--step %s: the branch name is too long to store without its host: pin a shorter one" % sid)
    if free:
        map_pins(repo, [b for b in picks["step"].values() if b not in _UNRESOLVED])
    blob = checked(_git_in(repo, json.dumps(stored) + "\n", "hash-object", "-w", "--stdin"))
    tree = checked(_git_in(repo, "100644 blob %s\tpicks.json\n" % blob, "mktree"))
    # the store's own identity, as the fleet queue's commits carry: a host whose identity is only in GIT_AUTHOR_*
    # (which _git_in drops) still writes its picks
    commit = checked(_git_in(repo, "Ship picks for %s\n" % rel, "commit-tree", tree, extra=PICKS_IDENTITY))
    ref = "refs/ship-picks/" + picks_name(rel)
    if remote:
        checked(git(repo, "push", "--force-with-lease=%s:%s" % (ref, sha), "origin", "%s:%s" % (commit, ref),
                    timeout=120), push=True)
    else:
        checked(git(repo, "update-ref", ref, commit, sha or "0" * len(commit)))


def queue_branch(repo, branch):
    """A queue repo word and branch as a resolved checkout/branch pair, as predecessor reads resolve them."""
    if not repo or not branch:
        return None
    path = Path(repo)
    path = landed.after_here(path) if path.is_absolute() else landed._projects() / path
    return path.resolve(), branch


def entry_builds(repo, e, sid, topic, rel, main, refs):
    """True when queue entry E builds SID of REL: its branch's own briefs or commits say so, or it holds the step's
    topic and its branch names no other doc of the slug (a redesign under a new date shares the topic)."""
    branch = e["branch"]
    if names_step(repo, branch, e.get("topic") or topic, rel, sid, main=main, refs=refs, own_only=True):
        return True
    if e.get("topic") != topic:
        return False
    own, backups = _branch_candidate_refs(repo, branch, refs=refs)
    here = [r for r in own + backups if git(repo, "rev-parse", "--verify", "--quiet", r).returncode == 0]
    return not _branch_names_other_doc(repo, branch, rel, "refs/remotes/origin/" + main, here, strict=True)


def pin_conflicts(repo, entries, sid, pin, topic, rel, main, refs, previous=None):
    """Name every conflicting entry and its transitive waiting dependents before any write. PREVIOUS is a branch (or a
    set of them) known to build SID already: a kept pin, or the branch discovery gives the step without the pin."""
    known = set(previous) if isinstance(previous, (set, frozenset, list, tuple)) else {previous}
    known.discard(None)
    keys = {_UNRESOLVED[b]["key"] for b in known if b in _UNRESOLVED}   # a pin no ref answers may still be running
    conflicts = []
    for e in entries:
        pair = queue_branch(e.get("repo"), e.get("branch"))
        if pair is None or pair[0] != repo.resolve() or e.get("branch") == pin or not entry_holds(e):
            continue
        if e["branch"] not in known and siderefs.branch_key(e["branch"]) not in keys and not (pin and entry_builds(repo, e, sid, topic, rel, main, refs)):
            continue
        waiting = {pair}
        while True:
            more = {queue_branch(x.get("repo"), x.get("branch")) for x in entries if any(
                queue_branch(w.get("repo") or x.get("repo"), w.get("branch")) in waiting
                for w in x.get("after") or [] if isinstance(w, dict))}
            more.discard(None)
            if more <= waiting:
                break
            waiting.update(more)
        dependents = sorted({x["branch"] if queue_branch(x.get("repo"), x["branch"])[0] == pair[0]
                             else "%s:%s" % (x["repo"], x["branch"]) for x in entries
                             if x is not e and queue_branch(x.get("repo"), x.get("branch")) in waiting})
        selection = "--step %s=%s" % (sid, pin) if pin else "--clear-picks (%s)" % sid
        conflicts.append("%s conflicts with the queue entry of %s; cancel that entry and dependents %s first "
                         "(dispatch BRANCH --cancel)" % (selection, e["branch"], ", ".join(dependents) or "(none)"))
    return conflicts


def picks_conflicts(repo, entries, rows, pins, typed, kept, clear, elsewhere, rel, main, refs, unpinned=None):
    """Every conflict the picks meet (pin_conflicts' lines). PINS are the picks' pins, TYPED the ids typed in this
    call, ROWS the plan with its waits resolved, UNPINNED the branch discovery gives a typed pin's step without it
    (its running entry conflicts too). A finished step has none, nor does a kept pin whose row starts nothing (held,
    or landed). A clear has one only where the step leaves its previous pin's branch: none where discovery finds that branch again, or holds
    the step naming it among several. A cleared pin of a step the doc dropped counts unless another step has its branch.
    A kept pin no ref here answered is compared as the branch of its key, where the plan found that one."""
    by_key = {siderefs.branch_key(b): b for b in [*(r["branch"] for r in rows if r["branch"]),
                                                  *(b for hits in elsewhere.values() for _, b in hits)]}
    kept = dict(kept, step={sid: by_key.get(_UNRESOLVED[b]["key"], b) if b in _UNRESOLVED else b
                            for sid, b in kept["step"].items()})
    found = []
    for row in rows:
        sid, pin, previous = row["id"], pins.get(row["id"]), kept["step"].get(row["id"])
        if row["status"] in DONE or (pin and sid not in typed and row["state"] in ("done", "held")):
            continue
        if not pin:
            among = previous in {b for _, b in elsewhere.get(sid) or []}
            if not clear or not previous or row["branch"] == previous or (row["state"] == "held" and among):
                continue
        known = {previous, (unpinned or {}).get(sid)} if pin and sid in typed else previous
        found.extend(pin_conflicts(repo, entries, sid, pin, row["topic"], rel, main, refs, previous=known))
    if clear:
        ids, resolved = {r["id"] for r in rows}, {r["branch"] for r in rows}
        for sid, previous in kept["step"].items():
            if sid not in ids and previous not in resolved:
                found.extend(pin_conflicts(repo, entries, sid, None, "", rel, main, refs, previous=previous))
    return found


def slug_of(rel):
    stem = Path(rel).stem
    m = STEM_RE.match(stem)
    return re.sub(r"[^a-z0-9-]+", "-", (m.group("slug") if m else stem).lower()).strip("-")


def topic_of(slug, n):
    tail = "-s%d" % n
    return (slug[:TOPIC_MAX - len(tail)].rstrip("-") or "ship") + tail


def host_name():
    h = os.environ.get("PICKUP_HOST")   # pickup's own stand-in for this machine's name
    if h:
        return re.sub(r"[^a-z0-9-]", "-", h.lower()).strip("-") or "host"
    c = landed.core()
    return c.host_name() if c else re.sub(r"[^a-z0-9-]", "-", os.uname().nodename.split(".")[0].lower())


def host_word(repo):
    """host_name() as pickup's seed in REPO will write it (the core's host_word), so the planned name is the seed's."""
    c = landed.core()
    try:
        return c.host_word(repo, host_name()) if c else host_name()
    except c.HostWordError as e:
        raise Stop(str(e))


def keel_parse(text, name):
    """keel parse on TEXT, written under NAME in a scratch folder: {steps, items}."""
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / name
        p.write_text(text, encoding="utf-8")
        try:
            r = subprocess.run([sys.executable, str(KEEL), "parse", str(p)], capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.SubprocessError) as e:   # a slow or missing keel: a refusal, never a traceback
            raise Stop("keel parse %s: %s" % (name, e))
    if r.returncode:   # keel's own refusal is exit 1 and a `memo: ` line; a python that could not run it exits 1 too
        kind = Rejected if r.returncode == 1 and re.search(r"(?m)^memo: ", r.stderr) else Stop
        raise kind("keel parse %s failed: %s" % (name, (r.stderr or r.stdout).strip()[-200:]))
    try:
        return json.loads(r.stdout)
    except ValueError:
        raise Stop("keel parse %s printed no JSON" % name)


def tier_of(who):
    m = re.match(r"\s*`([^`]+)`", who or "")
    return m.group(1).strip() if m else ""


def branch_refs(repo, whole=False):
    """{branch name: (unix time, where)} of every claude/* branch here and on origin (as last fetched). WHOLE: a listing git
    did not finish raises Stop, where no branch at all would be read as an answer."""
    r = git(repo, "for-each-ref", "--format=%(refname) %(committerdate:unix)", "refs/heads/claude", "refs/remotes/origin/claude")
    if whole and r.returncode:
        raise Stop("could not list the claude/* branches (git for-each-ref exit %d)" % r.returncode)
    found = {}
    for line in r.stdout.splitlines():
        ref, _, when = line.rpartition(" ")
        name = ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref[len("refs/remotes/origin/"):]
        try:
            t = int(when)
        except ValueError:
            t = 0
        if t >= found.get(name, (-1, ""))[0]:
            found[name] = (t, "here" if ref.startswith("refs/heads/") else "origin")
    return found


def _doc_is(doc, rel):
    """True when a brief's DOC names REL: as written, or an absolute (or ~) path ending in it (a brief written in
    another checkout names its own path, as keel's brief_doc_rel resolves it)."""
    doc = os.path.expanduser(doc)
    return doc == rel or (doc.startswith("/") and doc.endswith("/" + rel))


def _brief_steps(t, rel):
    """Step ids of REL named by T's Ship: or Steps: lines, or a `keel step <doc> S<n>` it asks the build to run:
    keel's brief_steps reads the last two, and Ship: is this module's own (the landing review: a step built under a brief that named it only by
    `keel step` was planned as a fresh seed)."""
    ids = set()
    t = t or ""
    ship = brief_ship(t)
    if ship and _doc_is(ship[0], rel):
        ids.add(ship[1])
    for m in re.finditer(r"^Steps:\s*(?P<ids>S\d+(?:\s*,\s*S\d+)*)\s+(?:of|in)\s+[`<]?(?P<doc>[^`>\s]+)", t, re.M):   # keel's brief_steps reads a fenced line too
        if _doc_is(m.group("doc").rstrip(".,;:)`>"), rel):
            ids.update(re.split(r"\s*,\s*", m.group("ids")))
    # keel's own text filter: a quoted or indented line (a lookout's thread) names no step the run builds
    own = "\n".join(l for l in t.split("The threads, as the lookout read them:", 1)[0].split("\n")
                    if not re.match(r"^(?: {4}|\t|\s*>)", l))
    for m in KEEL_STEP_CMD_RE.finditer(own):
        head = own[own.rfind("\n", 0, m.start()) + 1:m.start()]
        if re.search(r"\b(?:not|never|don['’]?t|do not)\s+(?:run\s+|call\s+)?[`'\"]?\s*(?:python3?\s+)?(?:[^\s`'\"]*/)?$",
                     head, re.I):
            continue   # "do not run `keel step …`", as keel reads it
        if _doc_is(m.group("doc"), rel):
            ids.add(m.group("id"))
    return ids


def _intent_refs(repo):
    """Set of claude/* branch names that have a build-intent ref locally or fetched from origin."""
    r = git(repo, "for-each-ref", "--format=%(refname)",
            "refs/build-intent-origin/claude", "refs/build-intent/claude")
    if r.returncode != 0:
        return set()
    out = set()
    for ref in r.stdout.splitlines():
        for pfx in ("refs/build-intent-origin/", "refs/build-intent/"):
            if ref.startswith(pfx):
                out.add(ref[len(pfx):])
                break
    return out


def _intent_briefs(repo, name, topic, live=False):
    """[text] of TOPIC briefs in NAME's live (intent.json) or retired (carried.json) build-intent ref; LIVE: the live one's
    alone, and origin's: a fire restores no other."""
    pat = re.compile(r"^docs/handoff/\d{4}-\d{2}-\d{2}-%s\.md$" % re.escape(topic))
    for ref in ("refs/build-intent-origin/" + name, "refs/build-intent/" + name)[:1 if live else 2]:
        r = git(repo, "ls-tree", "--name-only", ref)
        if r.returncode != 0:
            continue
        files = set(r.stdout.splitlines())
        entries = []
        if "intent.json" in files:
            s = git(repo, "show", "%s:intent.json" % ref)
            if s.returncode != 0:
                continue
            try:
                rec = siderefs.filled((json.loads(s.stdout) or {}).get("receipt") or {}, name)
            except (ValueError, AttributeError):
                continue
            if not isinstance(rec, dict) or (rec.get("branch") and rec.get("branch") != name):
                continue
            if isinstance(rec.get("brief_path"), str) and isinstance(rec.get("intent"), str):
                entries.append((rec["brief_path"], rec["intent"]))
            for key in ("older", "carried"):
                for pair in rec.get(key) or []:
                    if isinstance(pair, (list, tuple)) and len(pair) == 2 and all(isinstance(x, str) for x in pair):
                        entries.append((pair[0], pair[1]))
        elif "carried.json" in files and not live:
            s = git(repo, "show", "%s:carried.json" % ref)
            if s.returncode != 0:
                continue
            try:
                data = siderefs.filled(json.loads(s.stdout) or {}, name)
            except ValueError:
                continue
            if not isinstance(data, dict) or (data.get("branch") and data.get("branch") != name):
                continue
            for pair in data.get("carried") or []:
                if isinstance(pair, (list, tuple)) and len(pair) == 2 and all(isinstance(x, str) for x in pair):
                    entries.append((pair[0], pair[1]))
        else:
            continue
        return [txt for p, txt in entries if pat.match(p)]
    return []


def _status_names_branch(repo, ref, rel, sid, name):
    """True when REF's Action-plan status for SID in REL names NAME (not as an `after` dependency)."""
    shown = git(repo, "show", "%s:%s" % (ref, rel))
    if shown.returncode != 0:
        return False
    n = sid[1:] if sid[:1] in "Ss" else sid
    for line in plan_lines(shown.stdout):
        m = STEP_LINE.match(line)
        if m and m.group("n") == n:
            sm = re.search(r"\bstatus:\s*(.*)$", line)
            return bool(sm) and name in status_branches(sm.group(1))
    return False


def _docs_in_text(text):
    """Set of `.md` doc paths explicitly named in TEXT as a build target (`Ship:`, `Steps:`, `keel step`, `build(s)`).
    Revert commit subjects return an empty set; fenced and 4-space/tab-indented code blocks are ignored."""
    t = text or ""
    subj = t.strip().split("\n", 1)[0]
    if re.match(r'^Revert\s+"', subj):
        return set()
    docs = set()
    ship = brief_ship(t)
    if ship:
        doc = ship[0].rstrip(".,;:)`>")
        if doc.endswith(".md"):
            docs.add(doc)
    body = own_lines(t)
    for m in re.finditer(r"^Steps:\s*S\d+(?:\s*,\s*S\d+)*\s+(?:of|in)\s+[`<]?(?P<doc>[^`>\s]+)", body, re.M):
        doc = m.group("doc").rstrip(".,;:)`>")
        if doc.endswith(".md"):
            docs.add(doc)
    own_t = "\n".join(l for l in body.split("The threads, as the lookout read them:", 1)[0].split("\n")
                      if not re.match(r"^\s*>", l))
    for m in KEEL_STEP_CMD_RE.finditer(own_t):
        head = own_t[own_t.rfind("\n", 0, m.start()) + 1:m.start()]
        if re.search(r"\b(?:not|never|don['’]?t|do not)\s+(?:run\s+|call\s+)?[`'\"]?\s*(?:python3?\s+)?(?:[^\s`'\"]*/)?$",
                     head, re.I):
            continue
        docs.add(m.group("doc"))
    for m in re.finditer(r"\bbuilds?\s+S\d+(?:\s*,\s*S\d+)*\s+(?:of|in)\s+[`<]?(?P<doc>[^`>\s]+)", body, re.I):
        head = body[body.rfind("\n", 0, m.start()) + 1:m.start()]
        if re.search(r"\b(?:not|never|don['’]?t|do not)\s+$", head, re.I):
            continue
        doc = m.group("doc").rstrip(".,;:)`>")
        if doc.endswith(".md"):
            docs.add(doc)
    return docs


def _msg_step_parts(msg, rel):
    """(explicit_rel_ids, slug_only_ids) of REL named by commit message MSG.
    Revert commits (`Revert "..."`) return empty sets. Explicit-rel matches (`Ship:`, `Steps:`, `keel step`,
    `build(s) S<n> of/in <doc>` over own_lines) name REL directly; slug-only matches (`(<slug> S<n>)` at subject end)
    name only the date-less slug and require cross-doc isolation checks before attributing a branch."""
    text = msg or ""
    subj = text.strip().split("\n", 1)[0]
    if re.match(r'^Revert\s+"', subj):
        return set(), set()
    body = own_lines(text)
    explicit = set(_brief_steps(body, rel))
    for m in re.finditer(r"\bbuilds?\s+(?P<ids>S\d+(?:\s*,\s*S\d+)*)\s+(?:of|in)\s+[`<]?(?P<doc>[^`>\s]+)",
                         body, re.I):
        head = body[body.rfind("\n", 0, m.start()) + 1:m.start()]
        if re.search(r"\b(?:not|never|don['’]?t|do not)\s+$", head, re.I):
            continue
        doc = m.group("doc").rstrip(".,;:)`>")
        if _doc_is(doc, rel):
            explicit.update(x.upper() for x in re.split(r"\s*,\s*", m.group("ids")))
    slug_ids = set()
    slug = slug_of(rel)
    if slug:
        m = re.search(r"\(%s\s+(?P<ids>S\d+(?:\s*,\s*S\d+)*)\)\s*$" % re.escape(slug), subj)
        if m:
            slug_ids.update(re.split(r"\s*,\s*", m.group("ids")))
    return explicit, slug_ids - explicit


def msg_steps(msg, rel):
    """Step ids of REL a commit message names as its build: a Ship:/Steps: line, a `keel step` command,
    `build(s) S<n>[, S<m>] of/in <doc>`, or the repo's subject form `… (<slug> S<n>[, S<m>])`."""
    explicit, slug_ids = _msg_step_parts(msg, rel)
    return explicit | slug_ids


def _commit_has_rel(repo, sha, rel, strict=False):
    """False when commit SHA's tree lacks REL but holds another doc of REL's slug (a date-less `(<slug> S<n>)` then
    names that doc's step); True otherwise, a commit made before REL reached its branch included."""
    d = os.path.dirname(rel)
    r = git(repo, "ls-tree", "--name-only", sha, *(["--", d + "/"] if d else []), timeout=60)
    if r.returncode:
        if strict:
            raise Stop("could not inspect tree of commit %s for %s (git ls-tree exit %d): %s"
                       % (sha[:12], rel, r.returncode, r.stderr.strip()[:200]))
        return False
    files = [f.strip() for f in r.stdout.splitlines() if f.strip()]
    if rel in files:
        return True
    return not any(f.endswith(".md") and slug_of(f) == slug_of(rel) for f in files)


def _branch_names_other_doc(repo, own, rel, base, cand_refs, cache=None, strict=False):
    """True when branch OWN (its own-topic briefs across CAND_REFS, build-intent refs, or commits in BASE..ref)
    explicitly names another doc of REL's slug as its build target."""
    if cache is not None and own in cache:
        return cache[own]
    own_topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", own.rsplit("/", 1)[-1])
    docs = set()
    for ref in cand_refs:
        texts = briefs_at(repo, ref, own_topic)
        if texts is None:
            if strict:
                raise Stop("could not read briefs of %s for cross-doc check" % ref)
            if cache is not None:
                cache[own] = True
            return True
        for t in texts:
            docs.update(_docs_in_text(t))
    for t in _intent_briefs(repo, own, own_topic):
        docs.update(_docs_in_text(t))
    if base:
        for ref in cand_refs:
            r = git(repo, "log", "--format=%B%x00", "%s..%s" % (base, ref), timeout=120)
            if r.returncode:
                if strict:
                    raise Stop("could not read commits of %s for cross-doc check (git log exit %d): %s"
                               % (ref, r.returncode, r.stderr.strip()[:200]))
                if cache is not None:
                    cache[own] = True
                return True
            for msg in r.stdout.split("\0"):
                if msg.strip():
                    docs.update(_docs_in_text(msg))
    # only another doc of REL's own slug makes a `(<slug> S<n>)` ambiguous; a branch that also builds a doc of
    # another slug still says which of this slug's docs it builds
    other = any(not _doc_is(d, rel) and slug_of(d) == slug_of(rel) for d in docs)
    if cache is not None:
        cache[own] = other
    return other


def _msg_names_step(repo, base, ref, rel, sid, own=None, cand_refs=None):
    """True when a commit message in BASE..REF explicitly names SID of REL (or via date-less `(<slug> S<n>)` where
    REL exists in that commit's tree and the branch does not explicitly name another doc)."""
    r = git(repo, "log", "--format=%x00%H%x01%B", "%s..%s" % (base, ref))
    if r.returncode != 0:
        return False
    other_cache = {}
    branch = own or BACKUP_RE.sub("", _ref_branch(ref))
    cands = cand_refs if cand_refs is not None else [ref]
    for rec in r.stdout.split("\0"):
        sha, sep, msg = rec.partition("\x01")
        if not sep:
            continue
        sha = sha.strip()
        if not sha or not msg.strip():
            continue
        explicit, slug_ids = _msg_step_parts(msg, rel)
        if sid in explicit:
            return True
        if sid in slug_ids and _commit_has_rel(repo, sha, rel):
            if not branch or not _branch_names_other_doc(repo, branch, rel, base, cands, cache=other_cache):
                return True
    return False


def _step_branch_direct(repo, step, topic, refs, rel, main=None):
    """The step's branch by its status line or its own `<slug>-s<n>` topic (never `elsewhere`)."""
    for tok in re.findall(r"claude/[A-Za-z0-9._/-]+", step.get("status_text") or ""):
        tok = tok.rstrip(".,;)")
        own = re.match(r"^claude/[^/]+/\d{4}-\d{2}-\d{2}-(?P<t>[a-z0-9-]+)$", tok)
        # a branch the status names counts only where its brief or commits name this doc's step: `after claude/… lands`
        # names another step's branch, whose landing says nothing of this one
        if tok in refs and own and names_step(repo, tok, own.group("t"), rel, step["id"], main=main, refs=refs):
            return tok
    pat = re.compile(r"^claude/[^/]+/\d{4}-\d{2}-\d{2}-%s$" % re.escape(topic))
    for _, n in sorted(((t, n) for n, (t, _) in refs.items() if pat.match(n)), reverse=True):
        if names_step(repo, n, topic, rel, step["id"], main=main, refs=refs):
            return n
    return None


def step_branch(repo, step, topic, refs, rel, elsewhere=None, main=None):
    """The step's branch: one its status names (not done), else the newest `claude/<host>/<date>-<topic>` ref whose
    brief (at its tip, backup copies, build-intent ref, status/commit record, or history past origin/<main>) names this
    doc's step — a hand-named branch of the same topic, or another doc's of the same slug, is not this step's — else the
    newest branch of any topic whose brief or commits name it (ELSEWHERE, from briefs_naming: a step started by hand or
    by an old --next chain, so it is never seeded twice)."""
    direct = _step_branch_direct(repo, step, topic, refs, rel, main=main)
    if direct:
        return direct
    hits = (elsewhere or {}).get(step["id"]) or []
    return max(hits)[1] if hits else None


def _ref_branch(ref):
    if ref.startswith("refs/heads/"):
        return ref[len("refs/heads/"):]
    if ref.startswith("refs/remotes/origin/"):
        return ref[len("refs/remotes/origin/"):]
    return ""


def _branch_candidate_refs(repo, name, refs=None):
    """(own_refs, backup_refs) for branch NAME: when REFS (branch_refs) is given, NAME here and on origin and every
    BACKUP_RE backup in REFS folding to NAME, both spellings (absent ones are the caller's to drop); otherwise reads local and origin refs matching NAME and its
    BACKUP_RE backups."""
    if refs is not None:
        # both spellings, here and on origin, as main's names_step read them: the older copy may hold the brief a
        # curated newer tip dropped (names_step's rev-parse filter drops the one that does not exist)
        own_refs = ["refs/heads/" + name, "refs/remotes/origin/" + name] if name in refs else []
        backup_refs = []
        for bn in sorted(refs):
            if bn != name and BACKUP_RE.sub("", bn) == name:
                backup_refs += ["refs/heads/" + bn, "refs/remotes/origin/" + bn]
        return own_refs, backup_refs
    own_refs = ["refs/heads/" + name, "refs/remotes/origin/" + name]
    backup_refs = []
    r = git(repo, "for-each-ref", "--format=%(refname)",
            "refs/heads/%s-*" % name, "refs/remotes/origin/%s-*" % name)
    if r.returncode == 0:
        for ref in r.stdout.splitlines():
            ref = ref.strip()
            bn = _ref_branch(ref)
            if bn and bn != name and BACKUP_RE.sub("", bn) == name:
                backup_refs.append(ref)
    return own_refs, backup_refs


def messages_naming(repo, refs, rel, main):
    """{step id: [(time, branch)]} of every claude/* branch whose own commits (past origin/<main>) name a step of REL
    as their build (msg_steps): a step started by hand under a brief with no Steps: line whose commits still say which
    step they build (comms-rigs S5, 2026-12-05). Uses `git log --stdin` (no ARG_MAX cliff) and `for-each-ref --contains`
    filtered against `names` so shared commits credit every containing active tip without stale-ref bleed. Date-less
    `(<slug> S<n>)` subject matches require REL in that commit's tree and reject branches naming another doc. Backup
    copies (BACKUP_RE) fold to their owning branch and drop when that branch is gone; git errors raise Stop."""
    names = {}
    by_own = {}
    for n, (t, where) in refs.items():
        own = BACKUP_RE.sub("", n)
        if own not in refs:
            continue
        ref = "refs/heads/" + n if where == "here" else "refs/remotes/origin/" + n
        names[ref] = (n, t)
        by_own.setdefault(own, []).append(ref)
    if not names:
        return {}
    base = "refs/remotes/origin/" + main
    if git(repo, "rev-parse", "--verify", "--quiet", base).returncode != 0:
        base = "refs/heads/" + main
        if git(repo, "rev-parse", "--verify", "--quiet", base).returncode != 0:
            raise Stop("could not resolve base branch %s for commit scan of %s" % (main, rel))
    # `^<base>` is a revision every git takes on --stdin; `--not` there needs git 2.42 (the oldest runner Mac has 2.37)
    stdin_refs = "\n".join(sorted(names) + ["^" + base]) + "\n"
    slug = slug_of(rel)
    grep_args = (["--grep", "(%s S" % slug] if slug else []) + ["--grep", rel]
    r = _git_in(repo, stdin_refs, "log", "--stdin", "--format=%x00%H%x01%B", "-F", "-i", *grep_args, timeout=300)
    if r.returncode:
        raise Stop("could not read the claude/* commits naming %s (git log exit %d): %s"
                   % (rel, r.returncode, r.stderr.strip()[:200]))
    found, other_cache, own_cache = {}, {}, {}

    def own_sids(own):
        """REL's steps OWN's own-topic briefs (on its refs) and build-intent ref name; Stop when one does not read."""
        if own not in own_cache:
            topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", own.rsplit("/", 1)[-1])
            sids = set()
            for ref in by_own.get(own) or []:
                texts = briefs_at(repo, ref, topic)
                if texts is None:
                    raise Stop("could not read the briefs of %s naming %s" % (ref, rel))
                for t in texts:
                    sids.update(_brief_steps(t, rel))
            for t in _intent_briefs(repo, own, topic):
                sids.update(_brief_steps(t, rel))
            own_cache[own] = sids
        return own_cache[own]

    for rec in r.stdout.split("\0"):
        sha, sep, msg = rec.partition("\x01")
        if not sep:
            continue
        sha = sha.strip()
        if not sha:
            continue
        explicit, slug_ids = _msg_step_parts(msg, rel)
        if slug_ids and not _commit_has_rel(repo, sha, rel, strict=True):
            slug_ids = set()
        if not explicit and not slug_ids:
            continue
        c = git(repo, "for-each-ref", "--contains", sha, "--format=%(refname)",
                "refs/heads/claude", "refs/remotes/origin/claude", timeout=120)
        if c.returncode:
            raise Stop("could not map commit %s naming %s to its claude/* branches (git for-each-ref exit %d): %s"
                       % (sha[:12], rel, c.returncode, c.stderr.strip()[:200]))
        for ref in c.stdout.splitlines():
            ref = ref.strip()
            if ref not in names:
                continue
            n, _ = names[ref]
            own = BACKUP_RE.sub("", n)
            if own not in refs:
                continue
            t = refs[own][0]
            sids = set(explicit)
            if slug_ids and not _branch_names_other_doc(
                    repo, own, rel, base, by_own.get(own) or [ref], cache=other_cache, strict=True):
                sids.update(slug_ids)
            # a branch stacked on the naming commit (a `pickup seed --beside` of the next step) carries it, but its
            # own brief says which steps it builds: credit it only with those
            mine = own_sids(own)
            if mine:
                sids &= mine
            for sid in sids:
                if (t, own) not in found.setdefault(sid, []):
                    found[sid].append((t, own))
    return found


def several_named(elsewhere, sid):
    """The words for a step whose `elsewhere` discovery (briefs or commits) names more than one distinct branch, backup
    copies folded first; "" when 0 or 1 branch names it."""
    names = sorted({n for _, n in (elsewhere or {}).get(sid) or []})
    if len(names) < 2:
        return ""
    return "branches %s each name %s" % (", ".join(names), sid)


def briefs_naming(repo, refs, rel, main=None):
    """{step id: [(time, branch)]} of every claude/* branch (here or on origin, a backup copy or build-intent ref
    read as its branch) whose brief names a step of REL, whatever its topic; with MAIN, also one whose own commits
    name it as their build (messages_naming)."""
    names = {}
    for n, (t, where) in refs.items():
        own = BACKUP_RE.sub("", n)
        if own not in refs:
            continue
        names["refs/heads/" + n if where == "here" else "refs/remotes/origin/" + n] = (n, t)
    if not names:
        return {}
    r = git(repo, "grep", "-l", "-F", rel, *sorted(names), "--", "docs/handoff", timeout=300)
    if r.returncode not in (0, 1):   # 1 is no match; a ref pruned since for-each-ref (128) or a timeout (124) is no answer
        raise Stop("could not read the claude/* briefs naming %s (git grep exit %d)" % (rel, r.returncode))
    found = {}
    for line in r.stdout.splitlines():
        ref, _, path = line.partition(":")
        m = re.match(r"^docs/handoff/\d{4}-\d{2}-\d{2}-(?P<t>[a-z0-9-]+)\.md$", path)
        if ref not in names or not m:
            continue
        n, t = names[ref]
        own = BACKUP_RE.sub("", n)
        if own not in refs:
            continue
        # only the branch's own brief speaks for it: a brief of another topic its tree carries (a `pickup seed
        # --beside` follow-up's, one left on main) is that topic's branch's, never this one's (the landing review)
        if m.group("t") != re.sub(r"^\d{4}-\d{2}-\d{2}-", "", own.rsplit("/", 1)[-1]):
            continue
        if own != n:
            t = refs[own][0]
        shown = git(repo, "show", "%s:%s" % (ref, path))
        if shown.returncode:   # git grep just read it: skipped, a step two branches name would read as one's
            raise Stop("could not read %s of %s (git show exit %d)" % (path, own, shown.returncode))
        for sid in _brief_steps(shown.stdout, rel):
            if (t, own) not in found.setdefault(sid, []):
                found[sid].append((t, own))
    if main:
        for sid, hits in messages_naming(repo, refs, rel, main).items():
            for hit in hits:
                if hit not in found.setdefault(sid, []):
                    found[sid].append(hit)
    for own in sorted(_intent_refs(repo)):
        if own not in refs:
            continue
        t = refs[own][0]
        own_topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", own.rsplit("/", 1)[-1])
        for text in _intent_briefs(repo, own, own_topic):
            for sid in _brief_steps(text, rel):
                if (t, own) not in found.setdefault(sid, []):
                    found[sid].append((t, own))
    return found


def briefs_at(repo, ref, topic):
    """[text] of the TOPIC briefs at REF, oldest first; None when REF does not read."""
    pat = re.compile(r"^docs/handoff/\d{4}-\d{2}-\d{2}-%s\.md$" % re.escape(topic))
    r = git(repo, "ls-tree", "-r", "--name-only", ref, "--", "docs/handoff")
    if r.returncode:
        return None
    out = []
    for n in sorted(x for x in r.stdout.splitlines() if pat.match(x)):
        t = git(repo, "show", "%s:%s" % (ref, n))
        if t.returncode:
            return None
        out.append(t.stdout)
    return out


def newest_blob(repo, ref, topic):
    """The blob id of REF's newest TOPIC brief as git stores it ("" when none reads): the bytes, never text decoded
    and hashed again, which a CRLF or a byte that is not UTF-8 changes (ship-queue's fourth landing review)."""
    pat = re.compile(r"^docs/handoff/\d{4}-\d{2}-\d{2}-%s\.md$" % re.escape(topic))
    r = git(repo, "ls-tree", "-r", ref, "--", "docs/handoff")
    if r.returncode:
        return ""
    found = sorted((n, meta.split()[2]) for meta, _, n in (x.partition("\t") for x in r.stdout.splitlines())
                   if pat.match(n) and len(meta.split()) == 3)
    return found[-1][1] if found else ""


def names_step(repo, name, topic, rel, sid, main=None, refs=None, own_only=False):
    """True when NAME's brief (at its tip, BACKUP_RE backup copies, published/retired build-intent ref, its
    status/commit record on tip or backups, or the newest commit touching its brief past origin/<main>) names REL's
    step SID. OWN_ONLY: a branch whose own brief names other steps of REL is not judged by its commits, which it may
    have inherited (messages_naming's rule). The status and own-topic roads never ask for it: a branch that built the
    step before its brief moved on to the next one is still that step's."""
    own_refs, backup_refs = _branch_candidate_refs(repo, name, refs=refs)
    all_refs = own_refs + backup_refs
    own_sids = set()
    for ref in all_refs:
        for t in briefs_at(repo, ref, topic) or []:
            ids = _brief_steps(t, rel)
            own_sids.update(ids)
            if sid in ids:
                return True
    for t in _intent_briefs(repo, name, topic):
        ids = _brief_steps(t, rel)
        own_sids.update(ids)
        if sid in ids:
            return True
    if not main:
        main = landed.main_name(repo)
    base = "refs/remotes/origin/" + main
    if git(repo, "rev-parse", "--verify", "--quiet", base).returncode != 0:
        base = "refs/heads/" + main
        if git(repo, "rev-parse", "--verify", "--quiet", base).returncode != 0:
            base = None
    pat = "docs/handoff/[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]-%s.md" % topic
    existing_all = [r for r in all_refs if git(repo, "rev-parse", "--verify", "--quiet", r).returncode == 0]
    existing_own = [r for r in own_refs if r in existing_all]
    for ref in existing_own:
        if _status_names_branch(repo, ref, rel, sid, name):
            return True
    if not base:
        return False
    for ref in existing_all:
        if not (own_only and own_sids) and _msg_names_step(repo, base, ref, rel, sid, own=name, cand_refs=existing_all):
            return True
    for ref in existing_own:
        r = git(repo, "log", "-1", "--format=%H", "%s..%s" % (base, ref), "--", pat)
        sha = r.stdout.strip() if r.returncode == 0 else ""
        if not sha:
            continue
        if any(sid in _brief_steps(t, rel) for t in (briefs_at(repo, sha, topic) or [])):
            return True
        if any(sid in _brief_steps(t, rel) for t in (briefs_at(repo, sha + "^", topic) or [])):
            return True
    return False


def seed_only(repo, name, main):
    """True when every tip of the branch (here and on origin) has only seed or brief commits past origin/<main>: a
    local seed ref left on the seeding host says nothing of work a run pushed from another host."""
    tips = []
    for ref in ("refs/heads/" + name, "refs/remotes/origin/" + name):
        r = git(repo, "rev-parse", "--verify", "--quiet", ref)
        if r.returncode == 0:
            tips.append(r.stdout.strip())
    if not tips:
        return False
    return all(seed_tip(repo, main, t) for t in tips)


def seed_tip(repo, main, tip):
    """True when TIP has only seed or brief commits past origin/<main>, and one at least."""
    # --no-merges: dispatch's --after merge of origin/<main> is no work (round 2's verifier)
    r = git(repo, "log", "--no-merges", "--format=%s", "refs/remotes/origin/%s..%s" % (main, tip))
    subs = [x for x in r.stdout.splitlines() if x.strip()]
    return not r.returncode and bool(subs) and all(x.startswith(("Seed: ", "Brief: ")) for x in subs)


def queue_entries(dispatch, repo=None, topics=()):
    """The fleet queue's entries, by `dispatch --queue --json` ([] where this host has no queue home). A listing that
    fails, does not parse or says a store did not read is a Stop: dispatch counts an unreadable queue as an entry,
    and a ship that read it as empty would put queued steps again."""
    try:
        r = subprocess.run([str(dispatch), "--queue", "--json"], capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        raise Stop("could not list the queue: %s" % e)
    if r.returncode:
        raise Stop("could not list the queue (dispatch --queue --json exit %d: %s)"
                   % (r.returncode, ((r.stderr or r.stdout).strip().splitlines() or ["it said nothing"])[-1]))
    try:
        d = json.loads(r.stdout)
    except ValueError:
        raise Stop("dispatch --queue --json printed no JSON")
    if not isinstance(d, dict):
        raise Stop("dispatch --queue --json printed no listing")
    bad = [b for b in d.get("bad_stores") or [] if isinstance(b, dict) and b.get("store")]
    if (d.get("unreadable") or d.get("bad_stores")) and stores_hold(repo, bad or [{"store": "*"}], topics):
        raise Stop("the queue did not read (%s): a step queued there would be put again — run it again once it reads"
                   % (d.get("why") or ", ".join(map(str, d.get("bad_stores") or [])) or "unreadable"))
    return d.get("entries") or []


def stores_hold(repo, bad, topics=()):
    """Whether a store that did not read could hold one of REPO's steps: queue_holds' rule, which dispatch holds a
    branch by (a store this repo never routes to holds nothing; the landing review, round 3), and any of this ship's
    own step keys (TOPICS) among a store's cached keys, which the stand-in branch below never matches (the fourth
    landing review: a torn local store holding S3's entry read as holding nothing). No repo, or no queue_holds here,
    holds."""
    if repo is None:
        return True
    try:
        import queue_holds
        mine = {queue_holds.key_of(repo, "claude/ship/0000-00-00-%s" % t) for t in topics}
        if any(mine & set(b.get("keys") or []) for b in bad):
            return True
        # a step branch's name is not known yet: the key never matches, the store's routing of the repo decides
        return queue_holds.Holds._store_holds(repo, "claude/ship/0000-00-00-ship", bad)
    except Exception:  # noqa: BLE001  # cq: broad-except an unreadable rule holds, as queue_holds reads it
        return True


def set_doc(repo, main, rel, slug, cache):
    """keel parse of the file SLUG names in REL's nested set on origin/<main> (`entry` the entry), or None when REL is
    in no set or the set has no such file. keel's set_names rule, read from file names: a set shares one date, the
    entry is `<topic>-<date>.md` and each component `<topic>-<slug>-<date>.md` (the landing review: `after: regatta D2`
    in docs/goals-2026-10-24.md names docs/goals-regatta-2026-10-24.md, never a doc of its own)."""
    key = ("set", rel, slug)
    if key not in cache:
        cache[key] = None
        d, name = posixpath.split(rel)
        m = STEM_RE.match(name[:-3]) if name.endswith(".md") else None
        if m:
            date = name[-len("2026-01-01.md"):-3]
            r = git(repo, "ls-tree", "--name-only", "refs/remotes/origin/%s" % main, (d + "/") if d else ".")
            names = {posixpath.basename(n) for n in r.stdout.splitlines()} if r.returncode == 0 else set()
            topic = name[:-len("-" + date + ".md")]
            # the entry, as keel's set_names takes it: the shortest prefix topic of REL's, a file of the same date, whose
            # text links REL; else REL itself (round 5: an unrelated shorter same-date doc is no entry)
            cands = [t for t in ["-".join(topic.split("-")[:i]) for i in range(1, len(topic.split("-")))]
                     if "%s-%s.md" % (t, date) in names]
            entry = topic if name in names else None
            for t in cands:
                e = git(repo, "show", "refs/remotes/origin/%s:%s" % (main, posixpath.join(d, "%s-%s.md" % (t, date))))
                if e.returncode == 0 and name in {posixpath.basename(x.strip("<>").split("#")[0]) for x in
                                                  re.findall(r"\]\((<[^>\n]+>|[^)\s]+)\)", e.stdout)}:
                    entry = t
                    break
            want = None
            if entry and slug == "entry":
                want = "%s-%s.md" % (entry, date)
            elif entry and "%s-%s-%s.md" % (entry, slug, date) in names:
                want = "%s-%s-%s.md" % (entry, slug, date)
            if want:
                wrel = posixpath.join(d, want)
                t = git(repo, "show", "refs/remotes/origin/%s:%s" % (main, wrel))
                if t.returncode == 0:
                    try:
                        cache[key] = (wrel, keel_parse(t.stdout, want))
                    except Stop:
                        cache[key] = None
    return cache[key]


def other_doc(repo, main, slug, cache):
    """keel parse of docs/<slug>-<date>.md on origin/<main> (the newest by date), or None."""
    if slug not in cache:
        # docs/ and docs/record/ (keel's homes: a built doc moves to the record), the newest by its date
        r = git(repo, "ls-tree", "--name-only", "refs/remotes/origin/%s" % main, "docs/", "docs/record/")
        names = sorted((n for n in r.stdout.splitlines()
                        if re.match(r"^docs/(?:record/)?%s-\d{4}-\d{2}-\d{2}\.md$" % re.escape(slug), n)),
                       key=lambda n: (n[-len("2026-01-01.md"):], n))
        parsed = None
        if names:
            t = git(repo, "show", "refs/remotes/origin/%s:%s" % (main, names[-1]))
            if t.returncode == 0:
                try:
                    parsed = (names[-1], keel_parse(t.stdout, Path(names[-1]).name))
                except Stop:
                    parsed = None
        cache[slug] = parsed
    return cache[slug]


def landed_verdict(repo, b, github=None, fetch=False):
    try:
        return landed.judge(str(repo), b, fetch=fetch, github=github)[0]
    except Exception:   # cq: broad-except a crashed reader reads unknown
        return "unknown"


def typed_pins(repo, picks, pins):
    """The ids pinned in this call, each on a branch that exists (a kept pin's may be gone: its step is held)."""
    typed = {p.partition("=")[0] for p in pins}
    for sid in typed:
        if not pick_branch_exists(repo, picks["step"][sid]):
            raise Stop("--step %s=%s: branch does not exist or is not a supported claude/* branch"
                       % (sid, picks["step"][sid]))
    return typed


def pin_rest(rel, sid):
    """What to do once a pin's branch landed part done: the pin decides its step until it is replaced, whatever the
    status line names."""
    return "mark it done, or seed its rest and pin that branch (`dispatch --ship %s --step %s=<new>`)" % (rel, sid)


def gone_pin(repo, sid, pin, rel):
    """Why a kept pin whose branch no longer exists holds its step: a proved landing is said, never read as a loss."""
    if landed_verdict(repo, pin) == "landed":
        return "kept --step %s=%s: its branch landed and is gone: %s" % (sid, pin, pin_rest(rel, sid))
    if pin in _UNRESOLVED:
        return "kept --step %s=%s: no branch known here has its key (%s), so its name is not known; pin another, or %s" % (
            sid, pin, _UNRESOLVED[pin]["key"][:12], CLEAR_HINT)
    return "kept --step %s=%s: branch is gone here and on origin; pin another, or %s" % (sid, pin, CLEAR_HINT)


def branch_state(repo, s, b, rel, main, queued, pinned=False, key_held=False):
    """The state and why of a step whose branch b was found (plan()'s branch road): done, held, queued, put or live."""
    v = landed_verdict(repo, b)
    unstamped = s.get("status") == "not started" or not (s.get("status_text") or "").strip()
    if v == "landed" and unstamped:
        return "done", "landed, its status not stamped yet"
    elif v == "landed":
        # a wip (`part done`), blocked or unreadable status ("in progress", which keel reads as no status)
        # whose first branch landed is no finished step: hold it, and its dependents with it, rather than read
        # the landing as the step's end (the landing reviews' picks)
        if pinned:
            return "held", "kept --step %s=%s: its branch landed: %s" % (s["id"], b, pin_rest(rel, s["id"]))
        said = s.get("status") or "%r (a status keel does not read)" % (s.get("status_text") or "").split(" — ")[0][:40]
        return "held", ("%s is %s and its branch landed: mark it done, or seed its rest and "
                        "stamp the step with that branch (keel step %s %s wip --branch <new> "
                        "--stamp), then run `dispatch --ship %s` again"
                        % (s["id"], said, rel, s["id"], rel))
    elif b in queued or (key_held and not pinned and seed_only(repo, b, main)):
        return "queued", ""
    elif seed_only(repo, b, main):
        if s.get("status") == "blocked":
            # a blocked step is held, attended or not, as the no-branch and landed roads hold it
            return "held", ("%s is blocked: unblock it in the doc, then run `dispatch --ship %s` "
                            "again" % (s["id"], rel))
        elif unattended():
            # its entry is gone: a first run cut short, or the owner's cancel (which an unattended caller is
            # refused) — no record tells them apart, so a run never undoes a person's word (the landing review)
            return "held", "no queue entry: run `dispatch --ship %s` attended to put it again" % rel
        else:
            return "put", ""
    else:
        return "live", ""


def fetch_ship_refs(repo, main):
    """Refresh the ship's branch, intent and picks snapshots, pruning only their own namespaces."""
    if git(repo, "remote", "get-url", "origin").returncode == 0:
        # --prune drops only these refspecs' own refs: a step branch gone from origin is read gone, never as its seed
        r = git(repo, "fetch", "-q", "--prune", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (main, main),
                "+refs/heads/claude/*:refs/remotes/origin/claude/*", timeout=300)
        if r.returncode:
            raise Stop("could not fetch origin/%s and its claude/* branches: %s" % (main, r.stderr.strip()[:200]))
        r = git(repo, "fetch", "-q", "--prune", "--no-tags", "origin",
                "+refs/build-intent/claude/*:refs/build-intent-origin/claude/*", timeout=120)
        if r.returncode:
            raise Stop("could not fetch origin's build-intent refs: %s" % r.stderr.strip()[:200])
        r = git(repo, "fetch", "-q", "--prune", "--no-tags", "origin",
                "+refs/ship-picks/*:refs/ship-picks-origin/*", timeout=120)
        if r.returncode:
            raise Stop("could not fetch origin's ship-picks refs: %s" % r.stderr.strip()[:200])


def _dead_seed(repo: Path, name: str) -> bool:
    """True when `pickup seed` would not read seed branch NAME as open: it landed, or it is this machine's copy of a
    branch gone from origin (any upstream of its own gone, as pickup reads it: _left_behind is stricter)."""
    if landed_verdict(repo, name) == "landed":
        return True
    r = git(repo, "for-each-ref", "--format=%(upstream:track)", "refs/heads/" + name)
    return r.returncode == 0 and r.stdout.strip() == "[gone]"


def _fresh_seed(repo: Path, sid: str, topic: str, planned: str, refs: dict, main: str, far: list) -> dict:
    """The row fields of step SID (FAR, the other projects its doc names), for which no branch was found: a seed under PLANNED, or held where an open Seed:-only
    branch has the topic. `pickup seed` refuses to seed beside it, and its brief does not name the step: whose work it
    is only the owner can say, with --step."""
    pat = re.compile(r"^claude/[^/]+/\d{4}-\d{2}-\d{2}-%s$" % re.escape(topic))
    stray = next((n for _, n in sorted(((t, n) for n, (t, _) in refs.items() if pat.match(n)), reverse=True)
                  if seed_only(repo, n, main) and not _dead_seed(repo, n)), None)
    if not stray:
        return {"state": "seed", "branch": planned}
    if far:   # a pin on it would hold the step too: it names no build (R5)
        return {"state": "held", "why": "%s is open in %s, and %s builds in another project: close that branch" % (stray, repo.name, sid)}
    return {"state": "held", "stray": True, "why": "%s is open, but its brief does not name this doc's %s: use --step "
            "%s=%s if it builds the step, or close it" % (stray, sid, sid, stray)}


def discover(repo, s, topic, refs, rel, main, elsewhere, queued, entries):
    """(direct, branch) discovery gives step S with no pin: its status line or own topic, else `elsewhere`; a branch
    no queue entry names yields to the queue's entry of the topic where that is this step's too."""
    direct = b = _step_branch_direct(repo, s, topic, refs, rel, main=main)
    if not b:
        hits = elsewhere.get(s["id"]) or []
        b = max(hits)[1] if hits else None
    if b and b not in queued:
        # the branch the queue's entry of this topic names, where it is this step's too, before a newer seed: a
        # second host's --ship that lost the race (its put refused on the clash, the fix round) holds a newer
        # seed of the step, which a re-run would put, and be refused, again and again
        # (only an entry that holds the key as the queue's put reads it: entry_holds)
        qb = next((e.get("branch") for e in entries if e.get("branch") in refs
                   and _entry_matches_step(e, repo.name, topic) and entry_holds(e)), None)
        if qb and qb != b and names_step(repo, qb, topic, rel, s["id"], main=main, refs=refs):
            b = direct = qb
    return direct, b


def plan(repo, rel, dispatch, fetch=True, pins=(), skip=(), only=None, clear=False, size_why=None):
    """The ship's plan: (header facts, [row per step]). Seeds and queues nothing (it fetches, and landed.py may keep
    a proof). SIZE_WHY, this call's --size-why, lets a step built in another project past far_fit's size rule."""
    main = landed.main_name(repo)
    if fetch:
        fetch_ship_refs(repo, main)
    shown = git(repo, "show", "refs/remotes/origin/%s:%s" % (main, rel))
    if shown.returncode:
        raise Stop("%s is not on origin/%s: each step's run reads its entry there, so land the doc first" % (rel, main))
    base = git(repo, "rev-parse", "--short", "refs/remotes/origin/%s" % main).stdout.strip() or "?"
    parsed = keel_parse(shown.stdout, Path(rel).name)
    steps = parsed.get("steps") or []
    if not steps:
        raise Stop("%s has no step under an Action plan heading" % rel)
    kept, picks_sha, picks_remote = read_picks(repo, rel, clear)
    picks = merge_picks(empty_picks() if clear else kept, steps, pins, skip, only)
    items = {i["id"]: i for i in parsed.get("items") or []}
    slug, today, host = slug_of(rel), datetime.date.today().isoformat(), host_word(repo)
    refs = branch_refs(repo)
    typed = typed_pins(repo, picks, pins)
    elsewhere = briefs_naming(repo, refs, rel, main=main)
    else_topics = [re.sub(r"^\d{4}-\d{2}-\d{2}-", "", (_UNRESOLVED[b]["branch"] if b in _UNRESOLVED else b).rsplit("/", 1)[-1])
                   for b in [*kept["step"].values(), *picks["step"].values(),
                             *(b for hits in elsewhere.values() for _, b in hits)]]
    step_topics = [topic_of(slug, s["n"]) for s in steps]
    entries = queue_entries(dispatch, repo, step_topics + else_topics)
    rname = repo.name
    entries = [e for e in entries if not entry_done(e)]   # a done or cancelled job queues nothing (round 2's review)
    queued = {e.get("branch") for e in entries if e.get("branch") and (
        _entry_repo_matches(e, rname) or (not e.get("repo") and any(_entry_matches_step(e, rname, t) for t in step_topics)))}
    queued_topics = {t for t in step_topics if any(_entry_matches_step(e, rname, t) for e in entries)}
    rows, by_id, holders, unpinned, sides = [], {}, {}, {}, {}
    for s in steps:
        topic = topic_of(slug, s["n"])
        planned = "claude/%s/%s-%s" % (host, today, topic)
        named = shipforeign.elsewhere(repo, projects_of(s.get("who")))
        row = {"id": s["id"], "n": s["n"], "what": s["what"], "topic": topic, "tier": tier_of(s.get("who")), "after": s.get("after") or [],
               "status": s.get("status"), "branch": None, "waits": [], "why": "", **({"far": True} if named else {})}
        pin = picks["step"].get(s["id"])
        pin_exists = bool(pin and pick_branch_exists(repo, pin))
        found = (discover(repo, s, topic, refs, rel, main, elsewhere, queued, entries)
                 if s.get("status") not in DONE and (not pin or s["id"] in typed) else (None, None))
        if pin:
            # the pin decides the step; the branch discovery would have used is the typed pin's conflict evidence
            # (a branch the status line names may be running the step under a brief that names another one)
            direct = b = pin if pin_exists else None
            if found[1] and found[1] != pin:
                unpinned[s["id"]] = found[1]
        else:
            direct, b = found
        if s.get("status") in DONE:
            row["state"] = "done"
        elif pin and not pin_exists:
            row["state"], row["why"] = "held", gone_pin(repo, s["id"], pin, rel)
        elif s.get("kind") == "human" or HUMAN_PART.search("%s %s" % (s.get("kind"), s.get("who") or "")):
            row["state"], row["why"] = "held", "a human step"
        elif s.get("kind") != "session":
            # keel reads any step that is not a session's as no session's build (a `project` step, a kindless one)
            row["state"], row["why"] = "held", ("project %s, not a session's build" % tier_of(s.get("who"))
                                                if s.get("kind") == "project" else "no session names who builds it")
        elif not direct and b and several_named(elsewhere, s["id"]):
            # one step's `elsewhere` commits or briefs name more than one branch: never a guess at which builds it
            row["state"], row["why"] = "held", ("%s: stamp the live branch in the doc (keel step %s %s wip --branch "
                                                "<branch> --stamp), use --step %s=BRANCH, or drop the stale one"
                                                % (several_named(elsewhere, s["id"]), rel, s["id"], s["id"]))
        elif b and b in holders and by_id[holders[b]]["state"] != "done":
            # one branch whose brief names two steps (Steps: S2, S3) is the first row's: this row puts nothing (a put
            # would wait on its own branch, which the queue refuses), and its dependents wait on that branch (round 5)
            first = by_id[holders[b]]
            row["branch"], row["why"] = b, "built on %s's branch" % first["id"]
            row["state"] = {"put": "queued", "held": "held"}.get(first["state"], first["state"])
        elif b:
            row["branch"] = b
            row["state"], row["why"] = branch_state(repo, s, b, rel, main, queued, pinned=bool(pin),
                                                    key_held=_key_held(entries, rname, topic, b))
        elif topic in queued_topics:
            # an entry of this topic whose branch is no proved step of this doc (another doc of the same slug, or a
            # branch never pushed): held and said, never read as this step's, so nothing waits on a branch unknown
            row["state"], row["why"] = "held", "a queue entry names %s, but no branch here proves it this doc's %s" % (topic, s["id"])
        elif s.get("status") == "not started":
            row.update(_fresh_seed(repo, s["id"], topic, planned, refs, main, named))
        else:
            row["state"], row["why"] = "held", shipforeign.no_branch(s, repo.name, named)
        if named and s.get("status") not in DONE and (row["branch"] or row["state"] != "held"):
            settle_far(repo, rel, row, far_side(repo, named, dispatch, step_topics, fetch, sides), fetch)
        elif not named and row["state"] == "put":
            settle_moved(repo, rel, row)
        rows.append(row)
        by_id[s["id"]] = row
        if row["branch"] and row["state"] != "seed" and row["branch"] not in holders:
            holders[row["branch"]] = s["id"]
    apply_picks(rows, picks)
    resolve_waits(repo, main, slug, rows, by_id, items, rel,
                  far_fit(repo, main, rel, shown.stdout, rows, None if size_why else sized_keys(ship_why(rows, entries, rname, rel), rel)))
    conflicts = picks_conflicts(repo, entries, rows, picks["step"], typed, kept, clear, elsewhere, rel, main, refs,
                                unpinned=unpinned)
    keyed, size_why = ship_sizes(shown.stdout, rows, entries, rname, rel)
    return {"repo": str(repo), "doc": rel, "main": main, "base": base, "slug": slug,
            "picks": picks, "picks_sha": picks_sha, "picks_remote": picks_remote, "conflicts": conflicts, "replaces": replaces(shown.stdout, head=True),
            "size_problems": [w for _, w in keyed], "size_keys": [k for k, _ in keyed], "size_why": size_why}, rows


def far_side(repo: Path, named: list, dispatch: Path, topics: list, fetch: bool, cache: dict) -> tuple:
    """(clone, the queue's entries, "") for the projects NAMED by a step of a doc in REPO: the clone admitted, its refs
    fetched and the queue read once a project (CACHE); or (None, [], why), which holds that project's rows alone (R9, R10)."""
    key = tuple(named)
    if key not in cache:
        try:
            root = shipforeign.clone_of(repo, named)
            if fetch:
                fetch_ship_refs(root, landed.main_name(root))
            cache[key] = root, queue_entries(dispatch, root, topics), ""
        except (shipforeign.Unread, shipforeign.Final) as e:
            cache[key] = None, [], str(e)
        except Stop as e:
            cache[key] = None, [], "project %s: %s" % (named[0], " ".join(str(e).split()))   # one line: closing() prints it
    return cache[key]


def settle_far(repo: Path, rel: str, row: dict, side: tuple, fetch: bool) -> None:
    """ROW, a step built in another project, whose return (its branch in REPO) plan()'s own arms judged: the build read
    beside it, in far_side's SIDE, and the pair's state as states.md of the design has it. A branch of REPO whose brief has
    no `Built in:` line would build the step here, so it holds the row, landed or not (R5). The row's `project`, `build` and
    `build_state` (find_build's word, or `unread`) are a foreign row's alone. FETCH: find_build may."""
    root, entries, why = side
    state, back, word = row["state"], row["branch"], ""
    if state != "seed":
        topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", back.rsplit("/", 1)[-1])
        word = tip_built(repo, back, (rel, row["id"])) or next((w for at in ("refs/remotes/origin/", "refs/heads/") for w in [run_built(
            str(repo), at + back, topic, "", (rel, row["id"]), fetch=False)] if w), "")   # fetch_ship_refs has the intents
        if not word:
            # the branch in WHY alone: kept on the row, it would hold each local step it builds too
            row["state"], row["why"], row["branch"] = "held", shipforeign.no_word(back, repo.name, row["id"]), None
        if not word or state == "done":
            return
        row["project"], row["build"] = shipforeign.built_in(word)   # a held row's too: ship_why reads the build's entry by them
        row["build_state"] = "unread"
        if state == "held":
            return
        if root and not shipforeign.names_clone(row["project"], root):
            why = "its brief says `Built in: %s`, and the doc names project %s" % (word, root.name)
    if not why:
        there, build, why = find_build(root, (repo.name, rel, row["id"]), row["topic"], entries, row.get("build") or "", fetch)
        # one to be seeded has the row's own name; a finished entry's old one is in WHY alone
        row["project"], row["build"], row["build_state"] = root.name, back if there in shipforeign.UNBUILT else build or back, there
        was, (state, why) = state, shipforeign.paired(state, there, "%s:%s" % (root.name, build), why, unattended())
        if state != "live":   # whatever its build reads, a live return is told nothing
            state, why = far_words(repo, rel, row, (root, there, build), entries, was, state, why)
    elif state in ("queued", "live"):
        why = "its build was not looked at: " + why
    else:
        state = "held"
    if state == "held" and row["state"] == "seed":
        hold(row, why)
    else:
        row["state"], row["why"] = state, why or row["why"]


def far_words(repo: Path, rel: str, row: dict, found: tuple, entries: list, was: str, state: str, why: str) -> tuple:
    """settle_far's last word, (state, why): paired()'s STATE and WHY of ROW, whose return read WAS, with what clears it. FOUND
    is the build: its clone, find_build's word for it and its branch. A queued return whose build is to be put again
    is kept off the put (`back_queued`), and a blocked step's build stays off the queue, as main holds a blocked seed."""
    (root, there, build), back = found, row["branch"]
    own = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", (build or "").rsplit("/", 1)[-1])   # its fire reads the brief of the branch's own topic
    if there in ("seed", "moving"):
        # the newer tip's; one whose preparation took it off, the saved intent's own (first there, the older ones it took after
        # it); a copy here last, which may be the bare seed
        new, old = tips_of(root, build)
        texts = briefs_at(root, new, own) or _intent_briefs(root, build, own)[:1] or briefs_at(root, old, own)
        apart = shipforeign.tier_apart(texts[-1], row["tier"]) if texts else ""
        if apart:
            row["build_tier"] = apart
    if row["status"] == "blocked" and was == "queued" and (there, state) in (("seed", "put"), ("seed", "held"), ("gone", "held")):
        return "held", "%s%s is blocked: unblock it in the doc, then run `dispatch --ship %s` again" % (why + "; " if there == "gone" else "", row["id"], rel)
    if there == "seed" and was == "queued" and state == "put":
        row["back_queued"] = True
    pair = [("its build", root, build)] * (there in ("moving", "gone", "unknown")) + [("its return", repo, back)] * (was != "seed")
    held = [(what, at, b, next((e for e in entries if e.get("branch") == b and _entry_repo_matches(e, at.name) and entry_holds(e)), None))
            for what, at, b in pair]
    if there == "gone" and state == "held" and was != "seed":
        # `gone` is said of a branch this clone holds a trace of: a copy, or an archive's
        trace = git(root, "for-each-ref", "--sort=-committerdate", "--count=1", "--format=%(refname)",
                    *(at + build for at in ("refs/heads/", "refs/archive/", "refs/archive/origin/"))).stdout.strip()
        entry = held[0][3]
        brief = bool(entry and entry.get("kind") == "finish" or briefs_at(root, trace, own) or _intent_briefs(root, build, own, live=True))   # a landing's is off its tip
        why += shipforeign.restore_line(repo, rel, root, build, trace, row["id"], not entry and not seed_tip(root, landed.main_name(root), trace), brief) if trace else ""
    return state, "; ".join(w for w in [why, *(shipforeign.park_words(*x) for x in held)] if w)


def settle_moved(repo: Path, rel: str, row: dict) -> None:
    """ROW, a step the doc builds here, whose seed is to be put again: held where that seed is a return, which would lose its
    wait on the build it names and stamp the step with nothing built."""
    word = tip_built(repo, row["branch"], (rel, row["id"]))
    if word:
        row["state"], row["why"] = "held", ("%s records a build elsewhere (`Built in: %s`), and the doc names no other project for %s: "
                                            "name it there again, or take that build off the queue and close both branches, on origin and here" % (row["branch"], word, row["id"]))


def far_fit(repo: Path, main: str, rel: str, text: str, rows: list, let: Optional[set]):
    """resolve_waits' last word on a row whose build this run would seed, or put again, in another project: held, named, where the
    step is outside the step-size rule (R18; LET, the keys the ship's recorded --size-why let through, None for one typed
    now: the key a reason let through stays on the row, for the stamp) or its note is past what a prompt can hold (R10)."""
    def fit(row: dict) -> None:
        if row["state"] not in ("seed", "put") or row.get("build_state") not in shipforeign.TO_PUT:
            return   # a local step, or a return alone, whose build stands
        sizes = blueprintlib.plan_size_problems(text, only_ids={row["id"]}, keyed=True,
                                                count_ids={r["id"] for r in rows if r["state"] != "done"})
        for key, said in sizes:
            if let is not None and key not in let:
                row["size_held"] = "%s (built in %s: held by itself)" % (said, row["project"])   # for size_gate's refusal
                hold(row, "%s: pass --size-why TEXT to ship it anyway" % said)
                return
        sha = git(repo, "rev-parse", "refs/remotes/origin/" + main).stdout.strip()
        try:
            notes = carry_notes(text, row["id"]) + carry_lines(carry_at(repo, sha, rel, row["id"], strict=True))
            shipforeign.build_note((repo.name, rel, row["id"]), sha, text, carried_words(row["id"], notes), True)
        except (shipforeign.Unread, shipforeign.Final) as e:
            hold(row, str(e))
            return
        row["size_keys"] = [k for k, _ in sizes]
    return fit


def resolve_waits(repo, main, slug, rows, by_id, items, rel="", fit=None):
    """Each row's waits, in the doc's order of dependence: shared branches collapse to one vertex (branch_groups),
    joining external waits, dropping internal sibling waits while keeping direct self-waits, and propagating leader
    holds, state, and cycles across members. Each foreign build has build_waits of its own, joined from every step it
    builds, whichever return each has, before the first of them puts it; what holds one of those steps holds the build,
    and a build waiting on its unfinished return group is a cycle. FIT may hold a row once its own waits are known."""
    docs = {}

    def own_doc(m):
        d = m.group("doc")
        if not d:
            return True
        o = set_doc(repo, main, rel, d, docs) if rel else None
        return o[0] == rel if o else d in (slug, "entry")

    site, vertices = blueprintlib.build_site, branch_vertices(rows)
    resolved, guard = set(), 0
    while len(resolved) < len(rows) and guard <= len(rows):
        guard += 1
        for group in vertices:
            leader = group[0]
            if leader["id"] in resolved:
                continue
            member_ids = {m["id"] for m in group}
            builds = {site(m): {} for m in group if site(m) and m.get("build_state") in shipforeign.TO_PUT}
            mates = {b: {r["id"] for r in rows if site(r) == b} for b in builds}
            others = [r for r in rows if site(r) in builds and r["id"] not in member_ids]   # of these builds, by another return
            refs_per = [(m, [AFTER_RE.match(t.strip()) for t in m["after"]]) for m in group + others]
            # a same-doc qualified form (`<slug> S3`, an `entry` naming this doc) defers the vertex as a bare S3 does;
            # waits on other members of the same shared branch are internal and never defer resolution
            pend = [mr.group("id") + mr.group("n") for m, refs_s in refs_per
                    for mr in refs_s if mr and mr.group("id") == "S" and own_doc(mr)
                    and (m["id"] in member_ids or mr.group("id") + mr.group("n") not in mates[site(m)])]
            if any(p in by_id and p not in resolved and p not in member_ids for p in pend):
                continue
            resolved.update(member_ids)
            if len(group) == 1 and leader["state"] == "done":
                continue
            unqueued = blueprintlib._unqueued(group)
            propagate_group_hold(group, unqueued)
            waits, seen_waits = [], set()
            for member, refs_s in refs_per:
                b = site(member)
                for t, m in zip(member["after"], refs_s):
                    if not m:
                        hold_group(group, "after: %s does not read" % t, unqueued)
                        continue
                    tid = m.group("id") + m.group("n")
                    if m.group("id") == "G":
                        continue   # a goal is no hold, as keel_derive reads it
                    if not own_doc(m):
                        o = (set_doc(repo, main, rel, m.group("doc"), docs) if rel else None) or other_doc(repo, main, m.group("doc"), docs)
                        st = next((x.get("status") for x in (o[1].get("steps") or []) if x["id"] == tid), None) if o else None
                        if m.group("id") == "D":
                            it = next((x for x in (o[1].get("items") or []) if x["id"] == tid), None) if o else None
                            if not (it and it.get("answered") and not it.get("reopened")):
                                hold_group(group, "waits on %s, not answered" % t, unqueued)
                        elif st not in DONE:
                            hold_group(group, "waits on %s (%s)" % (
                                t, st or ("no such doc on origin/%s" % main if not o else "no such step")), unqueued)
                    elif m.group("id") == "D":
                        it = items.get(tid)
                        if not (it and it.get("answered") and not it.get("reopened")):
                            hold_group(group, "waits on %s, not answered" % tid, unqueued)
                    else:
                        p = by_id.get(tid)
                        if b in builds and p and tid not in mates[b] and p["state"] != "done":
                            builds[b][tid] = p["branch"]
                            if tid in member_ids:
                                hold_group(group, "%s build/return cycle: waits on %s on its return branch" % (member["id"], tid), unqueued)
                        if tid in member_ids and tid != member["id"]:
                            continue   # internal to the return branch, but not to a separate foreign build
                        if p is None or tid == member["id"]:
                            hold_group(group, "after: %s is no step of the doc" % tid, unqueued)
                        elif p["state"] == "held":
                            hold_group(group, "waits on %s, held" % tid, unqueued)
                        elif p["state"] != "done" and member["id"] in member_ids:
                            key = ("b", p["branch"]) if p["state"] != "seed" and p["branch"] and not p.get("back_queued") else ("id", tid)
                            if key not in seen_waits:
                                seen_waits.add(key)
                                waits.append((tid, p["branch"]))
            for member in group:
                member["waits"] = list(waits)
                if site(member) in builds:
                    member["build_waits"] = list(builds[site(member)].items())
            if fit:
                for member in group:
                    fit(member)
            propagate_group_hold(group, unqueued)
    for group in vertices:
        if group[0]["id"] not in resolved:
            unqueued = blueprintlib._unqueued(group)
            propagate_group_hold(group, unqueued)
            hold_group(group, "a cycle in after:", unqueued)
    blueprintlib.carry_holds(rows, vertices, shipforeign.TO_PUT)


AFTER_LINE = re.compile(r"^[\s*-]*[Aa]fter\**:\**\s+(?P<names>.*)$")


def ensure_pushed(top, row, failed):
    """A step's branch is on origin before it is put: the fire fetches it from there, and its dependents wait on a
    name other hosts must read. `pickup seed` exits 0 with "⚠ not pushed" when its push fails, and a seed made on an
    earlier run may be local only, so a local tip origin lacks is pushed once here (never forced); True when origin
    holds it (or the repo has no origin: nothing to push to), False (said in FAILED, the row held) when the push failed
    — pickup's own warning sits mid-line in its seeded line, which the relay never printed (the
    landing review of 2026-12-04, its pick A)."""
    b = row["branch"]
    if git(top, "remote", "get-url", "origin").returncode:
        return True
    loc, rem = "refs/heads/%s" % b, "refs/remotes/origin/%s" % b
    if git(top, "rev-parse", "--verify", "--quiet", loc).returncode:
        return True   # no local copy: whatever origin holds is the branch
    if (git(top, "rev-parse", "--verify", "--quiet", rem).returncode == 0
            and git(top, "merge-base", "--is-ancestor", loc, rem).returncode == 0):
        return True
    p = git(top, "push", "-q", "-u", "origin", "%s:%s" % (loc, loc), timeout=120)
    if p.returncode:
        said = (p.stderr or p.stdout).strip().splitlines()
        failed.append("%s: %s is not on origin and could not be pushed — %s" % (row["id"], b, said[-1] if said else "git push said nothing"))
        row["state"], row["why"] = "held", "its branch is not on origin"   # its dependents read it held and stay off
        return False
    print("%s pushed %s (it was on this machine only)" % (row["id"], b))
    return True


def _branch_brief(top: Path, branch: str) -> str:
    """Newest own-topic brief text on BRANCH (local or origin), or ""."""
    topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1])
    texts = None
    for ref in tips_of(top, branch):
        texts = briefs_at(top, ref, topic)
        if texts is not None:
            break
    return (texts or [""])[-1]


def _steps_line_ids(text: str, rel: Optional[str]) -> set:
    """Step ids of REL named on unfenced `Steps:` lines of TEXT."""
    ids = set()
    for m in re.finditer(r"^Steps:\s*(?P<ids>S\d+(?:\s*,\s*S\d+)*)\s+(?:of|in)\s+[`<]?(?P<doc>[^`>\s]+)",
                         own_lines(text), re.M):
        if not rel or _doc_is(m.group("doc").rstrip(".,;:)`>"), rel):
            ids.update(re.split(r"\s*,\s*", m.group("ids")))
    return ids


def _refresh_group_ids(top: Path, row: dict, rows: list, groups: dict, rel: str) -> set:
    """Step ids whose `Ship:` line refresh_after may rewrite for ROW: every step sharing ROW's branch
    (excluding foreign siblings when ROW is local), plus `done` step ids of REL when the branch's unfenced
    `Steps:` line for REL names one of them."""
    all_far = bool(row.get("project") or row.get("far"))
    ids = {m["id"] for m in groups.get(row.get("branch"), (row,))
           if all_far or (not m.get("project") and not m.get("far"))}
    ids.add(row["id"].split()[0])
    done_ids = {x["id"] for x in rows if x.get("state") == "done"}
    if done_ids and row.get("branch") and not row.get("fresh"):
        if _steps_line_ids(_branch_brief(top, row["branch"]), rel) & ids:
            ids |= done_ids
    return ids


def refresh_after(top, row, pickup, failed, group_ids=None, rel=None):
    """Before a seed made on an earlier run is put again, its brief's After: line made the plan's: dispatch merges that
    line with the typed --after at every put and fire, so a predecessor seeded anew under another name (its old seed
    archived) left the step waiting on a gone branch for good (round 5 of the landing review, its pick A). The newest
    brief is rewritten through `pickup brief --no-route` (a Brief: commit, pushed); True when it already agrees or was
    refreshed, False (said in FAILED) when it could not be."""
    if row.get("fresh"):
        return True
    text = _branch_brief(top, row["branch"])
    ship = brief_ship(text)
    allowed = set(group_ids) if group_ids is not None else {row["id"].split()[0]}
    if not ship or ship[1] not in allowed or (rel and not _doc_is(ship[0], rel)):
        return True   # no matching ship brief of this step/group: a brief written another road is never rewritten here
    if not row.get("project") and not row.get("far") and returns(text):
        return True   # a return brief's Built in:/After: belongs to its foreign build, never overwritten by a local owner

    rewritten = shipforeign.rewrite_after_text(
        text, dedup_branches(row["waits"]), row.get("doc_repo"), top, AFTER_LINE, SHIP_RE)
    if rewritten is None:
        return True
    body, want = rewritten
    try:
        p = subprocess.run([str(pickup), "brief", row["branch"], "--text", "-", "--repo", str(top), "--no-route"],
                           input=body, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as e:
        failed.append("%s: its brief's After: line could not be refreshed — %s" % (row["id"], e))
        return False
    if p.returncode and "as written — nothing to brief" in (p.stderr + p.stdout):
        return True   # origin holds this very brief already (another host refreshed it the same way)
    if p.returncode:
        said = (p.stderr or p.stdout).strip().splitlines()
        failed.append("%s: its brief's After: line could not be refreshed — %s" % (row["id"], said[-1] if said else "pickup brief said nothing"))
        return False
    print("%s briefed %s: After: %s" % (row["id"], row["branch"], ", ".join(want) or "(none)"))
    return True


def proves_build(root: Path, name: str, topic: str, word: tuple) -> bool:
    """Whether a TOPIC brief of branch NAME in the clone ROOT, at its tips or its saved intent, has the Ship: line WORD."""
    texts = [t for at in ("refs/remotes/origin/", "refs/heads/") for t in briefs_at(root, at + name, topic) or []]
    return any(shipforeign.ship_word(brief_ship(t)) == word for t in texts + _intent_briefs(root, name, topic))


def find_build(root: Path, word: tuple, topic: str, entries: list, built: str = "", fetch: bool = False) -> tuple:
    """(state, branch, why) of the build of a step built in another project, in that project's clone ROOT, as its refs were
    last fetched (the states of docs/ship-other-project-redo-2026-12-21/states.md; R8). WORD is the step as the build's
    Ship: line spells it, (repo, path, step); TOPIC the step's; ENTRIES the queue's, the finished ones too; BUILT the branch
    the return's `Built in:` line names, which is the build whatever else holds the topic. Without it a branch of the
    topic is one only by a brief with that very word, never by a commit or its topic alone; of several, the queue's, else
    one that landed, else one that holds work, else the newest seed. FETCH: a merged pull request's head may be fetched. The state is one of
        moving (a queue entry, or work of its own), seed (neither), landed
        gone, unknown       off origin (a copy left here is no build that stands), GitHub's word asked: not landed, or
                            this host cannot tell, a bare seed here that origin lacks too
        unproved, finished  not named by BUILT: a branch or an entry of the topic is no proved build (WHY says what it
                            lacks), whatever proved one stands beside it; an entry that ended, and no branch
        none                nothing holds the topic"""
    refs, name = branch_refs(root), root.name
    mine = [e for e in entries if _entry_matches_step(e, name, topic)]

    def over(e: dict) -> bool:   # a finish's tombstone (entry_holds) is an ended entry too
        return entry_done(e) or e.get("state") == "ended" and not entry_holds(e)
    live = [e for e in mine if not over(e)]
    queued = [e.get("branch") or "" for e in live]

    def judged(n: str) -> str:   # one off origin, whose merged pull request may be all that proves it, its head never fetched here
        v = landed_verdict(root, n, github="cached")
        v = landed_verdict(root, n, fetch=True) if v == "unknown" and fetch else v
        return "unknown" if v == "gone" and shipforeign.ever_merged(root, n) else v

    def spent(n: str) -> bool:   # a copy left here of one closed on origin, no one's work: never landed, or landed as another doc's step
        if n in queued or not _left_behind(root, n):
            return False
        stood = shipforeign.checked_out(root)
        if stood is None or n in stood or (
                n == today and (unattended() or not (   # `pickup seed` refuses that name; _recover_open_seed takes up this alone
                    seed_only(root, n, landed.main_name(root)) and proves_build(root, n, topic, word)))):
            return False
        v, texts = judged(n), (briefs_at(root, "refs/heads/" + n, topic) or []) + _intent_briefs(root, n, topic)
        return v == "gone" or v == "landed" and not any(Path(word[1]).stem in t for t in texts) and any(
            re.search(r"^(?:Ship|Steps):.*\.md\b", own_lines(t), re.M) for t in texts)
    today, back = "claude/%s/%s-%s" % (host_word(root), datetime.date.today().isoformat(), topic), bool(built)
    if not built:
        pat = re.compile(r"claude/[^/]+/\d{4}-\d{2}-\d{2}-%s" % re.escape(topic))
        of_topic = [n for _, n in sorted((t, n) for n, (t, _) in refs.items() if pat.fullmatch(n)) if not spent(n)]
        proved = [n for n in of_topic if proves_build(root, n, topic, word)]
        stray = [n for n in of_topic if n not in proved]
        if stray:
            return "unproved", stray[-1], "%s in %s has the step's topic, but its brief has no `Ship: %s:%s %s` line%s" % (
                (stray[-1], name) + word + (shipforeign.leftover(root, stray[-1]),))
        for b in queued:
            if b not in proved:
                return "unproved", b, "a queue entry of %s holds the step's topic for %s, which no brief here proves its build" % (
                    name, b or "no branch")
        if not proved:
            return ("finished", mine[-1].get("branch"), "a finished queue entry of %s has the step's topic (%s)" % (
                name, mine[-1].get("branch") or topic)) if mine else ("none", None, "")
        main = landed.main_name(root)
        built = queued[-1] if queued else max(reversed(proved), key=lambda n: (
            landed_verdict(root, n) == "landed", not seed_only(root, n, main)))
    stands = built in refs and not _left_behind(root, built)
    # a copy with no upstream may be of one origin has closed (dispatch's fire makes such): it stands, and GitHub may know it landed
    shown = stands and not git(root, "rev-parse", "-q", "--verify", "refs/remotes/origin/" + built).returncode
    v = landed_verdict(root, built) if shown else judged(built)
    if v == "landed":
        return v, built, ""
    if not stands:
        return ("gone" if v == "gone" else "unknown"), built, "" if back else shipforeign.leftover(root, built)
    at_queue = any(not over(e) and e.get("branch") == built and _entry_repo_matches(e, name) for e in entries)
    if at_queue or any(e.get("branch") in (None, "", built) for e in live):
        return "moving", built, ""
    if not seed_only(root, built, landed.main_name(root)):
        return "moving", built, ""
    # off origin, and GitHub's word not had: put again, one that landed would be built twice
    return ("seed" if shown or v != "unknown" else "unknown"), built, ""


UNPUT = "no queue entry: run `dispatch --ship %s` attended to put it again"


def _recover_open_seed(top: Path, head: dict, r: dict, dispatch: Path, text: str) -> Optional[tuple]:
    """When `pickup seed` says the step's branch is already open (pushed after plan() or run under --no-fetch) and
    that branch holds only Seed:/Brief: commits and its brief names the step, return ("queued"|"held"|"put", branch); else None."""
    m = re.search(r"is already open as (claude/\S+)", text or "")
    if not m:
        return None
    existing = m.group(1).rstrip(".,;:)")
    if git(top, "remote", "get-url", "origin").returncode == 0:
        git(top, "fetch", "-q", "--refmap=", "origin",
            "+refs/heads/%s:refs/remotes/origin/%s" % (existing, existing), timeout=60)
    if not (seed_only(top, existing, head["main"])
            and (proves_build(top, existing, r["topic"], head["word"]) if head.get("word") else
                 names_step(top, existing, r["topic"], head["doc"], r["id"], main=head["main"]))):
        return None
    try:
        entries = queue_entries(dispatch, top, [r["topic"]])
    except Stop:
        return None
    rname = top.name
    entries = [e for e in entries if not entry_done(e)]
    held = any(
        (e.get("branch") == existing and (_entry_repo_matches(e, rname)
                                          or (not e.get("repo") and _entry_matches_step(e, rname, r["topic"]))))
        for e in entries
    ) or _key_held(entries, rname, r["topic"], existing)
    if held:
        return ("queued", existing)
    if unattended():
        return ("held", existing)
    return ("put", existing)


def _seed_row(top: Path, head: dict, r: dict, dispatch: Path, pickup: Path, failed: list, text: str = "") -> bool:
    """Seed row R via `pickup seed`, recovering an already-open seed branch on origin; False skips put. TEXT is the brief
    of one of the two branches of a step built in another project."""
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
        f.write(text or brief_text(head, r))
        bf = f.name
    try:
        p = subprocess.run([str(pickup), "seed", r["topic"], "--file", bf, "--repo", str(top), "--no-start",
                            "--no-blueprint", "--no-route", "--base-origin"],
                           capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        # held and said, the run going on: a traceback here left later rows unsaid (round 2's review)
        p = subprocess.CompletedProcess([], 1, "", "it did not answer: %s" % e)
    finally:
        os.unlink(bf)
    m = re.search(r"^seeded (claude/\S+)", p.stdout, re.M)
    if p.returncode or not m:
        said = (p.stderr or p.stdout).strip().splitlines()
        rec = _recover_open_seed(top, head, r, dispatch, (p.stderr or "") + "\n" + (p.stdout or ""))
        if rec is not None:
            rstate, existing = rec
            r["branch"] = existing
            if rstate == "queued":
                r["state"] = "queued"
                print("%s queued %s (already)" % (r["id"], existing))
                return False
            if rstate == "held":
                # do not call hold(): it clears r["branch"] while state is "seed", whereas branch_state() keeps the
                # existing branch on the row so dependents still see the hold without re-queuing it unattended
                r["state"] = "held"
                r["why"] = UNPUT % head["doc"]
                print("%s held %s (%s)" % (r["id"], existing, r["why"]))
                return False
            r["state"], r["fresh"] = "put", False
            print("%s seeded %s (already)" % (r["id"], existing))
            return True
        hold(r, "its seed failed")
        failed.append("%s: pickup seed failed — %s" % (r["id"], said[-1] if said else "it said nothing"))
        return False
    r["branch"], r["state"], r["fresh"] = m.group(1), "put", True
    print("%s seeded %s" % (r["id"], r["branch"]))
    for line in (x.strip() for x in p.stdout.splitlines() if x.strip().startswith("⚠")):
        print("  " + line)
    return True


def _resolve_doc(a):
    """(top checkout, repo-relative doc path) from `queue`'s args, or Stop."""
    doc = Path(a.doc).expanduser()
    if a.repo and not doc.is_absolute():   # a path in the repo, read on origin/<main> whatever this checkout holds
        top, rel = top_of(Path(a.repo).expanduser().resolve()), doc.as_posix()
    else:
        doc = (doc if doc.is_absolute() else Path.cwd() / doc).resolve()
        if not doc.parent.is_dir():
            raise Stop("%s: no such folder" % a.doc)
        wt = git(doc.parent, "rev-parse", "--show-toplevel").stdout.strip()
        if not wt:
            raise Stop("%s is in no git checkout: give --repo" % a.doc)
        top, rel = top_of(doc), doc.relative_to(Path(wt).resolve()).as_posix()
        if a.repo and top_of(Path(a.repo).expanduser().resolve()) != top:
            raise Stop("%s is not in %s" % (a.doc, a.repo))
    if top is None:
        raise Stop("%s is no git checkout" % a.repo)
    return top, rel


def size_gate(head, size_why, rows=()):
    """The --size-why every put of this ship carries, or Stop: the owner's reason stamped with what is refused now, and
    what it let through of ROWS built in another project (far_fit), beside what the ship's earlier reason did; else the
    recorded reason, borrowed only where it let each problem through (sized_keys); else a refusal listing every open code
    step outside the step rule, those of ROWS too, though none of them refuses the ship: one reason lets all through."""
    held = [r["size_held"] for r in rows if r.get("size_held")]
    recorded = sized_keys(head["size_why"], head["doc"])
    if size_why:
        far = {k for r in rows for k in r.get("size_keys") or []}
        return sized_stamp(size_why, recorded | set(head["size_keys"]) | far, head["doc"])
    if head["size_why"]:
        let = head["size_problems"] or any(r.get("size_keys") for r in rows)   # one built elsewhere too: --at refuses on the line
        unseen = [w for k, w in zip(head["size_keys"], head["size_problems"]) if k not in recorded]
        if unseen:
            raise Stop("refused — open code steps outside the step rule that this ship's recorded --size-why did not "
                       "let through (300–999 expected code lines; pass --size-why TEXT to ship anyway):\n  "
                       + "\n  ".join(unseen + held))
        if let:
            print("step sizes: let through by this ship's recorded --size-why (%s)" % " ".join(head["size_why"].split())[:120],
                  file=sys.stderr)
        return head["size_why"]   # rides on each put, so the ship keeps its record while a step of it is queued
    if head["size_problems"]:
        raise Stop("refused — open code steps outside the step rule (300–999 expected code lines; pass --size-why TEXT to ship anyway):\n  "
                   + "\n  ".join(head["size_problems"] + held))
    return None


def cmd_queue(a):
    if a.clear_picks and (a.step or a.skip or a.only is not None):
        raise Stop("give --clear-picks alone; set new picks in a subsequent call")
    size_why = None
    if a.size_why is not None:
        if not a.size_why.strip() or len(a.size_why) > 2000:
            raise Stop("--size-why takes a reason (1–2000 characters)")
        size_why = a.size_why
    if a.json and not a.dry_run:
        # the JSON is the plan alone: progress lines after it would leave stdout no JSON (the fourth landing review)
        raise Stop("--json prints the plan only: give it with --dry-run")
    typed = bool(a.step or a.skip or a.only is not None or a.clear_picks)
    if typed and not a.dry_run and picks_refused():
        raise Stop("typed picks require an attended caller; use --dry-run to preview")
    dispatch = Path(a.dispatch or HERE / "dispatch")
    pickup = Path(a.pickup or HERE / "pickup")
    top, rel = _resolve_doc(a)
    head, rows = plan(top, rel, dispatch, fetch=not a.no_fetch, pins=a.step, skip=a.skip,
                      only=a.only, clear=a.clear_picks, size_why=size_why)
    size_why = size_gate(head, size_why, rows)
    if head["conflicts"]:
        if not a.dry_run:
            raise Stop("; ".join(head["conflicts"]))
        for conflict in head["conflicts"]:
            print("warning: " + conflict, file=sys.stderr)
    if a.dry_run and not a.no_fetch:   # pickup's own dry run asks origin
        dry_refused(top, head, rows, dispatch, pickup)
    if a.json:
        print(json.dumps({"head": head, "steps": rows}, indent=1))
    else:
        print(show(head, rows, a.dry_run))
    if a.dry_run:
        return 0
    if typed:
        write_picks(top, rel, head["picks"], head["picks_sha"], head["picks_remote"])
    # seeds in the order of dependence (plan's rows hold the doc's order, and a wait names an earlier-resolved row)
    groups = branch_groups(rows)
    order = topo(rows)
    failed = []
    for r in rows if head.get("replaces") else ():
        r["replaces"] = head["replaces"]   # what the doc's head says it replaces: each put hands it to the queue (put_row)
    # one pass in the order of dependence, each step seeded (where it must be) and put before any step after it, so
    # a predecessor that ends held holds its dependents before they are seeded or put
    for r in order:
        if r["state"] not in ("seed", "put"):
            continue
        sibs = siblings_of(rows, r, groups)
        for key in ("waits", "build_waits"):
            if key in r:
                r[key] = [(i, by(rows, i)["branch"]) for i, _ in r[key]]   # a predecessor seeded above has its real name
        bad = [(i, b) for i, b in blueprintlib.needs(r) if not b or by(rows, i)["state"] == "held"]
        if bad:
            # the predecessor named with its own reason: a refused put keeps its branch, and is no failed seed
            i, _ = bad[0]
            src = by(rows, i)
            why = "waits on %s, held: %s" % (i, src.get("why") or "its seed failed")
            if r["state"] == "put":   # its seed is there already: said, so the owner sees what stays off
                failed.append("%s: not queued — %s" % (r["id"], why))
            r["state"], r["why"], r["branch"] = "held", why, (r["branch"] if r["state"] == "put" else None)
        elif r.get("project"):
            extra = r["waits"] if (not r.get("back_queued")
                                   and any(m is not r and not m.get("project") and not m.get("far")
                                           for m in groups.get(r.get("branch"), ()))) else ()
            gids = _refresh_group_ids(top, r, rows, groups, head["doc"]) if not r.get("back_queued") else None
            kw = {k: v for k, v in (("extra_waits", extra), ("group_ids", gids if gids and len(gids) > 1 else None)) if v}
            queue_far(top, head, r, dispatch, pickup, failed, size_why, **kw)
        elif r["state"] == "put" or _seed_row(top, head, r, dispatch, pickup, failed):
            gids = _refresh_group_ids(top, r, rows, groups, head["doc"])
            put_seeded(top, r, dispatch, pickup, failed, size_why, head["doc"], group_ids=gids)
        hold_siblings(r, sibs)
    for f in failed:
        print("⚠ " + f, file=sys.stderr)
    if failed:
        print("dispatch --ship %s again once that is settled: it seeds and queues only what is missing" % head["doc"],
              file=sys.stderr)
    print(closing(failed, head["doc"], rows))
    return 1 if failed else 0


def put_seeded(top, r, dispatch, pickup, failed, size_why, doc, group_ids=None):
    """Row R, seeded, put on the queue: its branch on origin first, its brief's After: line the plan's."""
    if not ensure_pushed(top, r, failed):
        return
    if not refresh_after(top, r, pickup, failed, group_ids=group_ids, rel=doc):
        r["state"], r["why"] = "held", "its brief's After: line could not be refreshed"
        return
    put_row(top, r, dispatch, failed, size_why=size_why, doc=doc)


def far_refused(top: Path, head: dict, r: dict, dispatch: Path, pickup: Path) -> Optional[tuple]:
    """(why, branch, whether it stops the run short) where the return of row R, a step whose build is still to be seeded or put
    in another project, may not be seeded now; else None. A return another host has pushed since the plan is taken up only where
    it names a build that is open there."""
    root, found = top.resolve().parent / r["project"], (head["doc"], r["id"])
    no = shipforeign.seed_refused(pickup, top, r["topic"], shipforeign.return_brief(head, r, root.name, r["branch"] or "claude/x"))
    if not no:
        return None
    state, theirs = _recover_open_seed(top, head, r, dispatch, no) or ("", None)
    if not theirs:
        return no, None, True
    if state == "held":
        return UNPUT % head["doc"], theirs, False
    word = tip_built(top, theirs, found)
    if not word:
        return shipforeign.no_word(theirs, top.name, r["id"]), None, True
    if not shipforeign.open_there(root, word):
        return "%s names the build %s, which %s's origin does not show" % (theirs, word, root.name), theirs, True
    return None


def dry_refused(top: Path, head: dict, rows: list, dispatch: Path, pickup: Path) -> None:
    """What the real run would meet at far_refused, held in the dry run's ROWS, and the steps behind it (R17)."""
    groups, refused = branch_groups(rows), False
    for r in topo(rows):
        if r["state"] not in ("seed", "put"):
            continue
        sibs = siblings_of(rows, r, groups)
        behind = refused and next((i for i, _ in blueprintlib.needs(r) if by(rows, i)["state"] == "held"), None)
        if behind:
            hold(r, "waits on %s, held" % behind)
        elif r["state"] == "seed" and r.get("build_state") in shipforeign.TO_PUT:
            no = far_refused(top, head, r, dispatch, pickup)
            if no:
                hold(r, no[0])
                refused = True
        hold_siblings(r, sibs)


def queue_far(top: Path, head: dict, r: dict, dispatch: Path, pickup: Path, failed: list,
              size_why: Optional[str], extra_waits: Iterable = (), group_ids: Optional[set] = None) -> None:
    """Row R, a step built in another project (R7): its build seeded there, its return seeded here, both on origin, then the
    build put and the return put, waiting on that build alone; what an earlier run left done is passed over. So no build runs
    without the `Built in:` line that records it, and what fails holds the row, and its dependents with it."""
    root, sid = top.resolve().parent / r["project"], r["id"]
    build = back = None

    def stop(why: str) -> None:
        r["state"], r["why"], r["branch"] = "held", why, back and back["branch"]
    fresh = r["state"] == "seed" and r["build_state"] in shipforeign.UNBUILT
    if fresh or r["build_state"] == "seed":
        build = dict(r, id=sid + " build", doc_repo=top.name,
                     waits=[(i, "%s:%s" % (top.name, b)) for i, b in r.get("build_waits", r["waits"])],
                     **({} if fresh else {"state": "put", "branch": r["build"]}))
        no = far_refused(top, head, r, dispatch, pickup) if r["state"] == "seed" else None
        if no:   # the build would stand alone
            r["state"], (r["why"], r["branch"], stopped) = "held", no
            if stopped:
                failed.append("%s: not seeded — %s" % (sid, r["why"]))
            else:   # another host's, a moment old: no failure, as _seed_row has it
                print("%s held %s (%s)" % (sid, r["branch"], r["why"]))
            return None
    if fresh:
        there = dict(head, main=landed.main_name(root), word=(top.name, head["doc"], sid))
        seeded = _seed_row(root, there, build, dispatch, pickup, failed, shipforeign.build_brief(head, r))
        if not seeded and build["state"] != "queued":
            return stop("its build in %s: %s" % (root.name, build["why"]))
        r["build"] = build["branch"]
        build = build if seeded else None   # another host's run queued it in the meantime
    word = "%s:%s" % (root.name, r["build"])
    seen_b, back_waits = {word}, [(sid + " build", word)]
    for i, b in extra_waits:
        if b and b not in seen_b:
            seen_b.add(b)
            back_waits.append((i, b))
    back = dict(r, waits=back_waits, **({"state": "queued"} if r.get("back_queued") else {}))
    if r["state"] == "seed":
        seeded = _seed_row(top, head, back, dispatch, pickup, failed, shipforeign.return_brief(head, r, root.name, r["build"]))
        if back["branch"] and not back.get("fresh"):   # a second host's, made at once, on the queue already or not
            said = tip_built(top, back["branch"], (head["doc"], sid))
            if said != word:
                failed.append("%s: %s" % (sid, "%s names another build than %s%s: %s" % (
                    back["branch"], word, ", which stays off the queue" if build else "", said) if said else shipforeign.no_word(back["branch"], top.name, sid)))
                return stop("its return names %s" % ("another build" if said else "no build"))
        if not seeded and not (build and back["state"] == "queued"):   # queued, its build on no queue: that one is put below
            r.update({k: back[k] for k in ("state", "why", "branch")})
            return None
    pair = [(at, row) for at, row in ((root, build), (top, back)) if row and row["state"] != "queued"]
    if all([ensure_pushed(at, row, failed) for at, row in pair]):   # both, before either is put
        for at, row in pair:
            put_seeded(at, row, dispatch, pickup, failed, size_why,
                       head["doc"] if row is back else "%s:%s" % (top.name, head["doc"]),
                       group_ids=group_ids if row is back else None)
            if row["state"] == "held":
                break
    if build and build["state"] == "held":
        return stop("its build in %s: %s" % (root.name, build["why"]))
    r.update({k: back[k] for k in ("state", "why", "branch")})
    return None


def put_row(top, r, dispatch, failed, size_why=None, doc=""):
    """Row R's put: `dispatch <branch> --after …` for each wait, the plan's waits typed as well (a seed made another
    road, with no After: line, waits as the plan says). --queue-only: a topic another branch's entry holds (a second
    host's --ship seeding this step at once) is refused and the row held, never a one-shot that builds the step beside
    that entry (ship-queue's fix round, logbook #1323). A refused put holds the row, its branch kept: its dependents
    read it held and stay off the queue (the landing review)."""
    cmd = [str(dispatch), r["branch"], "--repo", str(top)]
    for b in dedup_branches(r["waits"]):
        cmd += ["--after", b]
    if size_why:
        cmd += ["--size-why", size_why]
    cmd.append("--queue-only")
    # each put is a plain fleet-queue entry: a typed session's id would take dispatch's typed-send road, which lays the
    # step on the scope's yard or makes this session every step's skipper, both unsaid (the landing review after
    # typed-send's rebase)
    penv = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
    penv[SHIP_STEP_ENV] = "%s %s %s" % (r["branch"], r["id"].split()[0], doc)   # the put's step identity (step_identity)
    penv[SHIP_REPLACES_ENV] = shipforeign.replaces_word(r)
    try:
        d = subprocess.run(cmd, capture_output=True, text=True, timeout=600, env=penv, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        # it may have put the entry: held and said, so the owner reads the queue before a re-run (round 2's review)
        d = subprocess.CompletedProcess(cmd, 1, "", "it did not answer (%s): read dispatch --queue before running "
                                        "--ship again" % e)
    said = (d.stdout.strip().splitlines() or d.stderr.strip().splitlines() or ["(nothing said)"])[-1]
    if d.returncode:
        failed.append("%s: dispatch %s refused (exit %d) — %s" % (r["id"], r["branch"], d.returncode,
                                                                     (d.stderr.strip().splitlines() or [said])[-1]))
        r["state"], r["why"] = "held", "its put was refused"
    else:
        print("%s queued %s" % (r["id"], r["branch"]))
        for line in [x for x in d.stderr.splitlines() if x.startswith("dispatch-queue: Replaces ")]:
            print("  " + line)   # the start the queue gave the ship, or why it gave none (ship-order S2)


def by(rows, sid):
    return next(r for r in rows if r["id"] == sid)


def brief_ship(text):
    m = SHIP_RE.search(own_lines(text))
    return (m.group("doc"), m.group("step")) if m else None


SHIP_STEP_ENV = "DISPATCH_SHIP_STEP"   # put_row's word to its put: "<branch> S<n> <doc>", for a brief with no Ship: line


def step_identity(text, key, branch):
    """queue-root-cause S25: {kind, ship, repo, doc, step} of the ship's doc step BRANCH builds in the repo of registry key
    KEY, or None: the brief TEXT's own `Ship:` line, else the step `dispatch --ship` hands its put of this very branch.
    A doc in another clone (`R:<path>`) is R's step. SHIP is shipid.py's id of the doc in its own repo: a run's
    DISPATCH_SHIP is the same for a doc of the build's repo alone."""
    import shipid  # noqa: PLC0415
    ship = brief_ship(text)
    if not ship:
        b, sid, doc = (os.environ.get(SHIP_STEP_ENV, "").split(" ", 2) + ["", "", ""])[:3]
        ship = (doc, sid) if doc and b == branch else None
    if not ship:
        return None
    far = shipforeign.ship_word(ship)
    if far:
        key, doc, sid = far
    else:
        names = shipid.step_names("Steps: %s of %s" % (ship[1], ship[0])) if ":" not in ship[0] else []
        if not names or not key:
            return None
        doc, sid = names[0].rsplit(" ", 1)
    return {"kind": "doc", "ship": shipid.ship_id(key, doc=doc), "repo": key, "doc": doc, "step": sid}


def brief_built(text: str) -> Optional[str]:
    """The word of a return's `Built in: F:<branch>` line as written, a sentence's closing mark apart ("" for an empty one:
    shipforeign's built_in judges it), or None for a brief with no such line. A line that names no `claude/` branch, has no colon in its first word and goes on past it, a closing `(…)` aside, is prose."""
    for m in BUILT_RE.finditer(own_lines(text)):
        word, rest = m.group("word", "rest")
        if ":" in word or "claude/" in word + rest or re.fullmatch(r"\s*(\([^)]*\))?\s*", rest):
            return word.rstrip(".,;")
    return None


def returns(text: str) -> bool:
    """Whether the brief TEXT is a return's: a step's of its own repo's doc, with a `Built in:` line. One whose
    Ship: line names another repo's is a build, whatever else it holds, as note() has it."""
    ship = brief_ship(text)
    return ship is not None and shipforeign.ship_word(ship) is None and brief_built(text) is not None


def fix_round(text):
    """True when the brief's last section is a fix round: build-review park's `## Build fix round` (`###` under a
    landing's fix round), or a stopped landing's `## Fix round`: handover.any_fix_round, the one judge."""
    import handover  # noqa: PLC0415
    return handover.any_fix_round(text)


def queued_after(repo, mine, newest):
    """(doc, step, branch, waits) of a ship seed not landed whose brief builds a step NEWEST's Steps: names, or None:
    the next step of a plain branch (a hand seed, an old --next chain) is queued already by `dispatch --ship`, whatever
    that seed's After: line waits on (this branch, another, or nothing: a --next beside it builds the step twice under
    another topic, ship-queue's fix round, logbook #1324). WAITS is the seed's After: names as written, "" for none.
    A seed landed (landed.py) builds nothing more; one it cannot judge counts as queued. Reads each candidate seed's
    newest brief at its tip, here or on origin as last fetched."""
    named = {}
    for m in re.finditer(r"^Steps:\s*(?P<ids>S\d+(?:\s*,\s*S\d+)*)\s+(?:of|in)\s+[`<]?(?P<doc>[^`>\s]+)",
                         own_lines(newest), re.M):
        for sid in re.split(r"\s*,\s*", m.group("ids")):
            named.setdefault(m.group("doc"), set()).add(sid)
    if not named:
        return None
    refs = branch_refs(repo)
    for doc, sids in sorted(named.items()):
        for sid in sorted(sids):
            topic = topic_of(slug_of(doc), int(sid[1:]))
            pat = re.compile(r"^claude/[^/]+/\d{4}-\d{2}-\d{2}-%s$" % re.escape(topic))
            for n, (_, where) in sorted(refs.items()):
                if n == mine or not pat.match(n):
                    continue
                texts = briefs_at(repo, ("refs/heads/" if where == "here" else "refs/remotes/origin/") + n, topic)
                text = (texts or [""])[-1]
                ship = brief_ship(text)
                if not ship or ship[1] != sid or not (_doc_is(ship[0], doc) or _doc_is(doc, ship[0])):
                    continue   # another doc of the same slug is no seed of this step (the fix round's build review)
                try:
                    v = landed.judge(str(repo), n, fetch=False)[0]
                except Exception:   # cq: broad-except a crashed reader reads unknown, which counts as queued
                    v = "unknown"
                if v == "landed":
                    continue
                afters = [AFTER_LINE.match(l).group("names").strip() for l in own_lines(text).splitlines()
                          if AFTER_LINE.match(l)]
                return (doc, sid, n, " ".join(a for a in afters if a))
    return None


def return_fixing(text: str) -> bool:
    """Whether a return's brief TEXT is on a fix round, a cut one handed back (`## Continue from here`) included."""
    import handover  # noqa: PLC0415
    return fix_round(text) or handover.fixes_owed(text)


def unhomed(wt: Path, text: str, note: str) -> list:
    """The carry files NOTE hands the return's run in WT on the brief TEXT that did not come home: HEAD does not hold the
    build's text there (main's own older copy is not it), and no commit of the branch wrote or removed the file: one it wrote
    otherwise, or took out, may be a mend, which only the landing's review can tell."""
    files = shipforeign.handed(note) if returns(text) else {}
    try:
        own = shipforeign.brought(wt, list(files)) if files else {}
    except shipforeign.Unread:
        own = {}   # its files are judged by their text alone
    shown = {p: git(wt, "show", "HEAD:" + p) for p in files if p not in own}
    return [p for p, r in shown.items() if r.returncode or r.stdout.rstrip("\n") != files[p]]


def only_stamps(wt: Path, text: str, note: str) -> bool:
    """Whether a return's run in WT on the brief TEXT, given NOTE, has the stamp alone left: every file it was handed came
    home. A fix round is there to change something."""
    return bool(returns(text) and note) and not return_fixing(text) and not unhomed(wt, text, note)


def first_built(texts: Iterable[str], found: tuple) -> str:
    """The word of the first of the briefs TEXTS that is a return of FOUND's step, (doc, step), however its path is spelled."""
    def same(ship):
        a, b = (os.path.normpath(os.path.expanduser(s[0])) for s in (ship, found))
        return ship[1] == found[1] and (_doc_is(a, b) or _doc_is(b, a))

    for t in texts:
        if returns(t) and same(brief_ship(t)):
            try:
                shipforeign.built_in(brief_built(t))
            except shipforeign.Final:   # refused at its own fire, so no return ever ran on it: taking the line out mends it
                continue
            return brief_built(t)
    return ""


def tip_built(repo: Path, branch: str, found: tuple) -> str:
    """The build BRANCH, a return of FOUND's step, names now, by the newest brief with such a line at its newer tip; "" for none."""
    topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1])
    return next((w for ref in tips_of(repo, branch) for w in [first_built(reversed(briefs_at(repo, ref, topic) or []), found)] if w), "")


def run_built(repo: str, ref: str, topic: str, started: str, found: tuple, fetch: bool = True) -> str:
    """The `Built in:` word of FOUND's step, (doc, step), where the branch REF is its return: off the brief its run started
    from (the blob STARTED), or any of TOPIC at its tip, its -raw backup, its own commits since origin/<main> (one rewritten in
    place) or, for a host with none, its published intent, fetched here if FETCH; "" where none has one. A doc is the same however
    its path is spelled. A fetch that fails refuses no ordinary step: the copy here is read."""
    texts = [git(repo, "cat-file", "blob", started).stdout] if started else []
    for r in (ref, ref + "-raw"):
        texts += briefs_at(repo, r, topic) or []
    if not first_built(texts, found):
        for sha in git(repo, "log", "--format=%H", ref, "^refs/remotes/origin/" + landed.main_name(repo), "--", "docs/handoff").stdout.split():
            texts += briefs_at(repo, sha, topic) or []
    word, name = first_built(texts, found), re.sub(r"^refs/(?:heads|remotes/origin)/", "", ref)
    if word or not name.startswith("claude/"):
        return word
    if fetch:
        git(repo, "fetch", "-q", "--no-tags", "origin", "+refs/build-intent/{0}:refs/build-intent-origin/{0}".format(name), timeout=60)
    return first_built(_intent_briefs(repo, name, topic), found)


def lost_built(wt: Path, found: tuple) -> str:
    """run_built's word for the branch of the worktree WT, whose newest brief names FOUND's step and has no such line."""
    name = git(wt, "branch", "--show-current").stdout.strip()
    topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", name.rsplit("/", 1)[-1])
    return run_built(str(wt), "refs/heads/" + name, topic, "", found) if name else ""


def cmd_next_guard(repo, ref, topic, ship="", started=""):
    briefs = briefs_at(repo, ref, topic)
    if briefs is None:
        print("could not read %s's briefs" % ref, file=sys.stderr)
        return NEXT_UNKNOWN
    if briefs and fix_round(briefs[-1]):
        return NEXT_NOT
    found = None
    mine = ref.rsplit("refs/heads/", 1)[-1]
    words = (ship or "").split()
    if len(words) == 3 and words[2] == mine:   # the run's own marker, for its own branch only
        found = (words[0], words[1])
    # with no marker, the branch's step is its oldest Ship: brief's (the seed's; the -raw backup, which preparation
    # keeps, holds the older history): a next brief that carries a later step's Ship: line never reads as that step's
    # own seed, a restart (the fix round's build review)
    for r in (ref + "-raw", ref):
        if found:
            break
        for t in briefs_at(repo, r, topic) or []:
            found = brief_ship(t)
            if found:
                break
    if found and not (len(words) == 3 and words[2] == mine):
        # a seed's topic names its step (topic_of): a next brief written the seed's own day replaced the seed's file,
        # so its later step's Ship: line is no restart of that step (the build review's round 2)
        m = re.search(r"-s(\d+)$", topic)
        if m and topic == topic_of(slug_of(found[0]), int(m.group(1))) and found[1] != "S%s" % m.group(1):
            found = (found[0], "S%s" % m.group(1))
    if not found:
        held = queued_after(repo, mine, briefs[-1]) if briefs else None
        if held:
            # a plain branch --ship took over as a step: the step its next brief names is seeded and queued already,
            # whatever it waits on, so a --next would build it twice (ship-queue's sixth landing review; its fix round)
            print("%s was built outside the ship, but `dispatch --ship` queued %s (%s, %s): nothing scheduled. "
                  "Remove the next brief this run committed and end as a last step does; leave what %s must know as a "
                  "carry note in %s" % (mine, held[1], held[2],
                                        "waiting on %s" % held[3] if held[3] else "waiting on nothing",
                                        held[1], held[0]))
            return NEXT_SHIP
        return NEXT_NOT
    newest = briefs[-1] if briefs else None
    own = bool(started) and newest is not None and newest_blob(repo, ref, topic) == started
    if newest is not None and not own and continues(newest, found) and brief_built(newest) is None:
        built = run_built(repo, ref, topic, started, found)
        if built:   # the rest of a return, whose fresh run would be told to build in this repo what another built
            print("%s continues %s of %s, built in another project, but carries no `Built in: %s` line: its run would be "
                  "told to build the step here. Add that line beside its Ship: line, commit it, and run --next again"
                  % (mine, found[1], found[0], built))
            return NEXT_REFUSE
    if newest is not None and brief_ship(newest) == found and continues(newest, found) and not own:
        return NEXT_NOT   # the step's own seed brief: a (re)start of this step (`/pickup --fresh`), --next as before
    if newest is not None and continues(newest, found) and (not own if started else not brief_ship(newest)):
        if not brief_ship(newest):
            # the rest of the same step, but its fresh run would read no Ship: line: no ship note, no carry notes, no
            # marker, so its own end would --next a later step already waiting on the queue (round 2's verifier)
            print("%s continues %s of %s but carries no `Ship: %s %s` line: its run would start with no ship context "
                  "and could --next a later step already queued. Add that line to the brief, commit it, and run "
                  "--next again" % (mine, found[1], found[0], found[0], found[1]))
            return NEXT_REFUSE
        return NEXT_NOT   # the rest of the same step, written by this run, in a fresh run: --next as before
    far = shipforeign.ship_word(found)
    if far:   # a build: its doc, and any `dispatch --ship` of it, are the other repo's
        print("%s is %s of %s, a step of a ship of the %s repo: nothing scheduled. Its later steps are that repo's to queue, "
              "once %s's own branch there lands. Leave what they must know in %s/%s/<that step>-from-%s.md, remove the next "
              "brief this run committed, and end as a last step does; only a brief that names %s alone (the rest of this same "
              "step) and carries its Ship: line is --next'ed"
              % (mine, found[1], found[0], far[0], found[1], shipforeign.SHIP_CARRY, Path(far[1]).stem, found[1], found[1]))
        return NEXT_SHIP
    print("%s is %s of %s, a ship queued whole (dispatch --ship): nothing scheduled. Its later steps wait on the queue "
          "already, each on its after:; one held then (an unanswered D, a human step) is queued by `dispatch --ship %s` "
          "run again. Leave what they must know as carry notes, remove the next brief this run committed (keel "
          "landing reads its Steps:), and end as a last step does; only a brief whose Steps: names %s alone (the rest "
          "of this same step) and carries its Ship: line is --next'ed"
          % (mine, found[1], found[0], found[0], found[1]))
    return NEXT_SHIP


def ship_tier(text, read):
    """The tier ("" for none) the step a Ship: brief names holds in its doc's who:, or None (no Ship: line, a doc READ
    gives as None, no such step); keel parse failing raises Stop. READ(doc) is the doc's text: fired() reads the
    worktree's, review-gate's principal_brief the doc at HEAD, so the tier a run is given at fire is the tier its
    review is planned at, though the committed brief keeps the tier copied at ship time (the fifth landing review). None
    for a step built in another project, its build's brief and its return's alike: each one's own Tier: line stands (R13 of
    docs/ship-other-project-redo-2026-12-21.md)."""
    found = brief_ship(text)
    if not found or shipforeign.ship_word(found) or brief_built(text) is not None:
        return None
    doc, sid = found
    body = None
    for cand in doc_cands(doc):
        body = read(cand)
        if body is not None:
            break
    if body is None:
        return None
    parsed = keel_parse(body, posixpath.basename(doc))
    step = next((x for x in parsed.get("steps") or [] if x.get("id") == sid), None)
    return None if step is None else tier_of(step.get("who"))


def fired(wt, brief, ref=None):
    """The brief's text with its Tier: line taken from the step's session as the doc in WT reads it now, or None
    (no Ship: line, a doc or step that does not read): an earlier step that raised a later one's tier in the doc
    reaches that step's run, which the tier copied at ship time never did (the fourth landing review). With REF, the
    doc is read at that commit, as fired_step() reads it (the landing review, 2026-12-11)."""
    try:
        text = Path(brief).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    import blueprintlib  # noqa: PLC0415 — the sibling dispatch's tier_run reads the brief with
    own = blueprintlib.brief_tier(text)
    if own in blueprintlib.TIER_RUN or own == blueprintlib.TIER_UNCLEAR:
        # the brief's own principal line is a floor, as review-gate's ship_principal reads it: the doc raises a tier,
        # never lowers a principal one, so the run and its review keep one tier (the build review's round 1)
        return text

    def read(doc):
        if ref:
            shown = git(wt, "show", "%s:%s" % (ref, doc))
            return shown.stdout if shown.returncode == 0 else None
        try:
            return (Path(wt) / doc).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
    try:
        tier = ship_tier(text, read)
    except Stop:
        return None
    if tier is None:
        return None
    line = blueprintlib.TIER_LINE_RE   # the line brief_tier reads, bullet, bold or any case, is the one rewritten
    if line.search(text):
        return line.sub(lambda _: ("Tier: %s" % tier) if tier else "", text, count=1)
    if not tier:
        return text
    lines = text.split("\n")
    at = next((i + 1 for i, l in enumerate(lines) if l.startswith("Task:")), 1 if lines and lines[0].startswith("#") else 0)
    return "\n".join(lines[:at] + ["Tier: %s" % tier] + lines[at:])


def fired_step(wt, brief, ref=None):
    """(brief text, doc, step id, {id: step}) of a Ship: brief and its own doc as WT holds it, or None (no Ship: line, a
    doc or step that does not read). With REF, the doc is read at that commit (dispatch's `waits --ref origin/<main>`,
    where a vendor step's start merge was left to run-vendor and the worktree's copy predates main's: ships-default
    S2's fix round)."""
    try:
        claim = Path(brief).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    found = brief_ship(claim)
    if not found:
        return None
    doc, sid = found
    if ref:
        text = None
        for c in doc_cands(doc):
            shown = git(wt, "show", "%s:%s" % (ref, c))
            if shown.returncode == 0:
                doc, text = c, shown.stdout
                break
        if text is None:
            return None
    else:
        doc = doc_in(wt, doc)
        if doc is None:
            return None
        try:
            text = (Path(wt) / doc).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
    try:
        parsed = keel_parse(text, posixpath.basename(doc))
    except (OSError, Stop):
        return None
    steps = {x.get("id"): x for x in parsed.get("steps") or []}
    return (claim, doc, sid, steps) if sid in steps else None


def open_afters(steps, me, slug, mates=()):
    """What the step ME of STEPS ({id: step}) waits on in its own doc, of SLUG, that is stamped neither done nor
    superseded, as "S<n> (<status>)" strings; a wait on another of MATES, the steps ME's branch builds, is none. The
    queue fires a step once its after: branches land, but a step can land part done (a wip or blocked stamp, an idle
    branch's autofinish): fire then refuses the dependent rather than build on an unfinished predecessor (the landing
    review of 2026-12-04, its pick A). A landed step not stamped yet reads finished, as branch_state reads it; a step
    of another doc stays plan()'s to judge at ship time."""
    out = []
    for t in me.get("after") or []:
        m = AFTER_RE.match(t.strip())
        if not m or m.group("id") != "S" or (m.group("doc") and m.group("doc") != slug):
            continue   # `entry` names a set's entry doc in a component: plan()'s to judge, as another doc's step
        p = steps.get("S" + m.group("n"))
        if p is None or p.get("status") in DONE or (p is not me and p["id"] in mates):
            continue
        if p.get("status") == "not started" or not (p.get("status_text") or "").strip():
            continue   # not stamped: the queue proved the branches the brief's After: names landed; a step added to
            # after: since the ship is no branch the queue waits on, so it passes here as it did before this check
        out.append("%s (%s)" % (p["id"], p.get("status") or (p.get("status_text") or "").split(" — ")[0][:40]))
    return out


def fetch_own(wt, here):
    """Origin's picks, and what a preparation of branch HERE ("" for none) left there: its `-raw` copies and build
    intent. Each is a glob, since an exact refspec for an absent ref fails. Returns whether there is an origin."""
    r = git(wt, "remote", "get-url", "origin")
    if r.returncode in (124, 125):
        raise Stop("could not ask git for origin: %s" % r.stderr)
    if r.returncode:
        return False
    r = git(wt, "fetch", "-q", "--prune", "--no-tags", "origin", "+refs/ship-picks/*:refs/ship-picks-origin/*", *(
        ["+refs/heads/%s-raw*:refs/remotes/origin/%s-raw*" % (here, here),
         "+refs/build-intent/%s*:refs/build-intent-origin/%s*" % (here, here)] if here else []), timeout=120)
    if r.returncode:
        raise Stop("could not fetch origin's picks: %s" % r.stderr.strip()[:200])
    return True


def grouped_left(wt, claim, doc, sid, steps):
    """(what the steps WT's branch builds wait on outside it, "") for the brief CLAIM of step SID of DOC, or (None, why)
    where that group cannot be resolved. A step is this branch's as plan() has it, its queue entries apart: by its pin,
    else its status line or own topic, else the one branch whose brief or commits name it (two or more: nobody's, as
    plan() holds it). One stamped with a branch that is gone landed part done there, whatever the brief here says. A
    checkout of no claude/* branch stands for SID's own. Origin's claude/* refs are fetched only where another open step
    may be this branch's."""
    why = "its branches did not read"
    MUST_ANSWER.append(1)
    try:
        r, main = git(wt, "symbolic-ref", "-q", "--short", "HEAD"), landed.main_name(wt)
        if r.returncode not in (0, 1):
            raise Stop(why)
        here = r.stdout.strip() if r.stdout.startswith("claude/") else ""
        why = "fetch failed"
        remote = fetch_own(wt, here)
        why = "picks store unreadable, --clear-picks"
        pins = read_picks(wt, doc)[0]["step"]
        why = "its branches did not read"
        refs, named, elsewhere = branch_refs(wt, whole=True), _brief_steps(claim, doc), {}
        if here and here not in refs:
            raise Stop(why)
        others = [s for s in steps.values()   # the open ones plan() finds a branch for
                  if s["id"] != sid and s.get("status") not in DONE and s.get("kind") == "session"
                  and not HUMAN_PART.search("%s %s" % (s["kind"], s.get("who") or ""))]
        topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", here.rsplit("/", 1)[-1])

        def may_be_here(s):
            if s["id"] in pins:
                return pins[s["id"]] == here
            return (s["id"] in named or here in status_branches(s.get("status_text"))
                    or names_step(wt, here, topic, doc, s["id"], main=main, refs=refs))

        def where(s):
            b = pins.get(s["id"]) or _step_branch_direct(wt, s, topic_of(slug_of(doc), s["n"]), refs, doc, main=main)
            b = b or next((x for x in status_branches(s.get("status_text"))   # a path such as .claude/rules is no branch
                           if x not in refs and re.match(r"claude/[^/]+/\d{4}-\d{2}-\d{2}-", x)), None)
            hits = {n for _, n in elsewhere.get(s["id"]) or []} | ({here} if here and s["id"] in named else set())
            return b or (hits.pop() if len(hits) == 1 else None)

        def held_far(s):   # settle_far's rule: another project's step on a branch that is no return of it is held
            far = shipforeign.elsewhere(shipforeign.top_of(Path(wt)) or wt, projects_of(s.get("who")))
            return bool(far) and not tip_built(wt, here, (doc, s["id"]))

        group = [steps[sid]]
        if others and (not here or any(may_be_here(s) for s in others)):
            if remote:
                why = "fetch failed"
                fetch_ship_refs(wt, main)
                why = "picks store unreadable, --clear-picks"
                pins = read_picks(wt, doc)[0]["step"]
                why = "its branches did not read"
            refs = branch_refs(wt, whole=True)
            elsewhere = briefs_naming(wt, refs, doc, main=main)
            here = here or where(steps[sid])
            group += [s for s in others if here and where(s) == here and not held_far(s)]
        mates, left = {s["id"] for s in group}, []
        for s in group:
            for x in open_afters(steps, s, slug_of(doc), mates):
                if not any(y.startswith(x[:-1]) for y in left):
                    left.append(x if s["id"] == sid else "%s, for %s)" % (x[:-1], s["id"]))
        return left, ""
    except Exception:   # cq: broad-except whatever failed, the doc alone answers: a raise here would start the run (R15)
        return None, why
    finally:
        MUST_ANSWER.pop()


def own_finished(wt, brief):
    """"S<n> (<status>)" when origin/<main>'s copy of the Ship: brief's doc stamps the brief's own step done or
    superseded, else None (not stamped there, or nothing reads). The queue fires a step that another branch built or
    the owner superseded since --ship queued it (the fix round's build review): main's copy is read, never the
    worktree's, where the branch's own stamp (a fix round after a landing stopped) is no reason to refuse."""
    try:
        found = brief_ship(Path(brief).read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return None
    if not found:
        return None
    doc, sid = found
    doc = doc_in(wt, doc)
    if doc is None:
        return None
    shown = git(wt, "show", "refs/remotes/origin/%s:%s" % (landed.main_name(wt), doc))
    if shown.returncode != 0:
        return None
    try:
        parsed = keel_parse(shown.stdout, posixpath.basename(doc))
    except Stop:
        return None
    return stamped({x.get("id"): x for x in parsed.get("steps") or []}.get(sid))


def stamped(step):
    """"S<n> (<status>)" of a step done or superseded, else None."""
    return "%s (%s)" % (step["id"], step["status"]) if step and step.get("status") in DONE else None


def far_step(wt, brief):
    """(ship, root, commit, text, steps) of a brief whose Ship: line names another clone's doc (shipforeign's ship_word
    and source; STEPS, {id: step}, keel's parse of it), or None for any other brief. Raises shipforeign's Unread or
    Final."""
    try:
        found = brief_ship(Path(brief).read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return None
    ship = shipforeign.ship_word(found)
    if not ship:
        if found and ":" in found[0].split("/")[0]:   # dispatch's fire reads the same: a colon before any slash
            raise shipforeign.Final("Ship: %s names no file of a repo: another repo's doc is spelled R:<path>" % found[0])
        return None
    root, sha, text = shipforeign.source(wt, ship)
    word = "%s:%s" % ship[:2]
    try:
        parsed = keel_parse(text, posixpath.basename(ship[1]))
    except (OSError, Stop) as e:
        kind = shipforeign.Final if isinstance(e, Rejected) else shipforeign.Unread
        raise kind("%s: %s" % (word, " ".join(str(e).split())))
    steps = {x.get("id"): x for x in parsed.get("steps") or []}
    if ship[2] not in steps:
        raise shipforeign.Final("%s: its Action plan has no step %s on origin's main" % (word, ship[2]))
    return ship, root, sha, text, steps


def no_pick(root, sha, ship):
    """Raise where SHIP's step waits on an answer that picks no listed option, as `keel held` reads the doc at commit SHA
    in its own clone ROOT: Final for a hold, and for a step keel cannot judge, as dispatch's fire has a local one; Unread where git did not
    give keel the doc or its history just then, which says nothing of the doc: far_step read it, SHIP's step in it, at SHA."""
    word = "%s:%s %s" % ship
    try:   # from an empty folder: keel resolves a doc's path that exists where it stands, a link there to another doc too
        with tempfile.TemporaryDirectory() as empty:
            r = subprocess.run([sys.executable, str(KEEL), "held", ship[1], ship[2], "--repo", str(root), "--ref", sha],
                               capture_output=True, text=True, timeout=120, cwd=empty, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        raise shipforeign.Unread("%s: keel held: %s" % (word, e))
    lines = [x for x in r.stdout.splitlines() if x.strip()]
    held = [x[len("held: "):] for x in lines if x.startswith("held: ")]
    if r.returncode == 3 and held:
        raise shipforeign.Final("%s is held on an answer that picks no listed option — %s" % (
            word, " ".join(x.replace("%s %s " % ship[1:], "", 1) for x in held[:3])))   # named once: a park keeps 200 characters
    if r.returncode == 4:
        said = (lines or ["no reason said"])[-1]
        kind = shipforeign.Unread if re.search("history does not read|could not read|cat-file failed|is not on ", said) else shipforeign.Final
        raise kind("%s: keel could not judge its no-pick hold — %s" % (word, said))
    if r.returncode:
        raise shipforeign.Unread("%s: keel held could not tell (exit %d)" % (word, r.returncode))


def cmd_waits(wt, brief, ref):
    """0 every after: step of the brief's doc finished, WAITS_OPEN one is not (named), WAITS_SELF the step itself is done
    or superseded on origin/<main> (named), NO_SHIP none to read; any other exit (a crash's 1 included) could not tell.
    The steps the branch builds are judged as one (grouped_left). Where that cannot be told, the step's own after: in the
    doc decides, as it did before there were groups: WAITS_OPEN with the cause in brackets after the steps, on stdout
    since dispatch discards stderr, else WAITS_ALONE, which dispatch logs as could not tell and starts."""
    cause = ""
    far = far_step(wt, brief)
    if far:
        ship, root, sha, _, steps = far
        mine = stamped(steps[ship[2]])
        left = [] if mine else open_afters(steps, steps[ship[2]], slug_of(ship[1]))
        if not mine and not left:
            no_pick(root, sha, ship)
    else:
        mine = own_finished(wt, brief)
        found = None if mine else fired_step(wt, brief, ref)
        left = None
        if found:
            _, doc, sid, steps = found
            left = open_afters(steps, steps[sid], slug_of(doc))   # first: whatever happens below, this answer stands
            group, cause = grouped_left(wt, *found)
            left = left if cause else group
    if mine:
        print(mine)
        return WAITS_SELF
    if left is None:
        return NO_SHIP
    said = [", ".join(left)] * bool(left) + ["[from the doc alone: %s]" % cause] * bool(cause)
    if said:
        print(" ".join(said))
    return WAITS_OPEN if left else WAITS_ALONE if cause else 0


def continues(text, found):
    """True when the brief names the ship's own step of its doc and nothing else, read as keel reads a brief's steps
    (every Ship: and Steps: line and each `keel step` it asks for: the landing review, round 3, a later step named
    only by `keel step` or a second Steps: line read as this step's)."""
    doc, sid = found
    return _brief_steps(text, doc) == {sid}


def carried_words(sid, notes):
    """The note's paragraph on the carry NOTES for step SID."""
    if not notes:
        return "No carry note stands for %s at this start." % sid
    return ("Carry notes earlier steps left for %s, as this start read them:\n%s\nQuote each one in your record: "
            "your closing reply and the build's commit message." % (sid, "\n".join("- " + x for x in notes)))


def note(wt, brief, vendor=False, ref=None):
    """The paragraph a ship step's run is given, or None for a brief with no Ship: line. With REF (a
    vendor build's conflict with main left to run-vendor), the doc's carry notes and its carry folder are read at that
    commit too: what the worktree will hold once run-vendor merged it. A step of another clone's doc is given that doc
    (shipforeign.build_note), as its origin/<main> reads now whatever REF, this repo's commit, says. A doc grown past
    the cap since the build never refuses its landing review round: a vendor is given none (""), as run-vendor's
    ship_note_fence has it, and a Claude run, which takes one on the owner's answer alone, shipforeign.short_note. A step
    built in another clone and closed here is given what that build left (shipforeign.return_note)."""
    far = far_step(wt, brief)
    if far:
        ship, root, sha, text, _ = far
        import handover
        landing = handover.landing_review(Path(brief).read_text(encoding="utf-8", errors="replace"))
        if landing and vendor:
            return ""
        notes = carry_notes(text, ship[2]) + carry_lines(carry_at(root, sha, ship[1], ship[2], strict=True))
        try:
            return shipforeign.build_note(ship, sha, text, carried_words(ship[2], notes), vendor)
        except shipforeign.Final:   # its one refusal: the size
            if not landing:
                raise
            return shipforeign.short_note(ship, sha)
    try:
        text = Path(brief).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    found, built = brief_ship(text), brief_built(text)
    if not found:
        return None
    doc, sid = found
    placed = doc_in(wt, doc)
    if placed is None and (os.path.expanduser(doc).startswith("/") or ".." in Path(doc).parts):
        return None   # never another checkout's doc and carry folder (the fix round's build review), as fired() reads it
    doc = placed or doc
    if built is not None:
        import handover  # noqa: PLC0415
        if vendor and handover.landing_review(text):
            return shipforeign.round_note(doc, sid, built)
        return shipforeign.return_note(wt, doc, sid, built, KEEL, vendor, return_fixing(text))
    lost = lost_built(wt, found)
    if lost:   # a return's later brief, a stopped landing's fix round written by hand: never told to build the step here
        raise shipforeign.Final("%s of %s was built in another project, but the brief carries no `Built in: %s` line: add it "
                                "beside its Ship: line, commit it, and dispatch the branch again" % (sid, doc, lost))
    docfile = Path(wt) / doc
    shown = git(wt, "show", "%s:%s" % (ref, doc)) if ref else None
    if shown is not None and shown.returncode == 0:
        notes = carry_notes(shown.stdout, sid)
    else:
        try:
            notes = carry_notes(docfile.read_text(encoding="utf-8", errors="replace"), sid)
        except OSError:
            notes = []
    notes += carry_files(docfile, sid, carry_at(wt, ref, doc, sid) if ref else None)
    cdir = "%s/carry" % (Path(doc).parent / Path(doc).stem).as_posix()
    carried = carried_words(sid, notes)
    text = ("This branch builds %s of %s, a step of a ship queued whole (dispatch --ship): each later step of the doc "
            "that was not held then waits on the queue already, each on the steps its after: names, and starts once "
            "they land. Build the step as its entry in %s reads in this worktree now (%s), not from the brief, which only points there. %s "
            "Write no brief for a later step and never run dispatch --next for one: this overrides any line here that "
            "says a clean end writes the next step's brief (build-review park's fix round of this branch, and a brief "
            "for the rest of %s itself, its Steps: naming %s alone and carrying this brief's Ship: line, are the --next a ship step makes%s). Before your wrap-up, carry what later steps must know: where this step changed "
            "what a later step of %s will meet (one whose after: names %s, directly or through another), write it in "
            "the file %s/<that step>-from-%s.md (one file per later step, a few lines: a step built beside yours writes "
            "its own file, so neither conflicts over the doc), and edit that step's own text in %s only where the plan "
            "itself changed, never its `status:`; commit it on this branch, so it lands with this step and the "
            "dependent run reads it after its merge."
            % (sid, doc, doc,
               "origin's main is merged into it before your first turn" if ref else
               "where it waits on another step, dispatch merged origin's main in before this start", carried, sid, sid,
               # run-vendor keeps a rewritten brief only when the final answer names it (next_ready)
               "; name such a brief in your final answer" if vendor else "", doc, sid, cdir, sid, doc))
    if not vendor:
        text += (" Last, before your closing line, run `dispatch --ship %s` once more from the worktree: it queues a "
                 "later step that was held when the ship was queued and is free now (an answered D, a step done by "
                 "hand), and nothing twice; its output's lines are no closing line." % doc)
    else:
        # run-vendor's closing prompt asks for the hand-over line only "when this is the last step": the doc's later
        # steps wait on the queue, so a vendor must not read them as this branch's (the landing review, round 2)
        text += (" %s is this branch's last step: the doc's later steps are other branches' on the queue, so once %s "
                 "is built and nothing of it is open, end on the hand-over line." % (sid, sid))
    return text


NO_SHIP = 3   # `step` and `note`: the brief has no Ship: line; 1 (a crash) or anything else is could-not-tell
WAITS_OPEN = 6   # `waits`: a predecessor is unfinished; never 1, which a crash exits with (AGENTS.md's refuse-exit trap)
WAITS_SELF = 7   # `waits`: the step itself is stamped done or superseded on origin/<main>
WAITS_ALONE = 8   # `waits`, a doc of this repo: its branch's steps could not be told, and the doc alone refuses nothing
FAR_UNREAD, FAR_FINAL = 8, 9   # `note` and `waits`: another clone's doc did not read here now; refused for good (reason said)


def cmd_step(brief: str, built: bool) -> int:
    """Print BRIEF's step as `<doc> <Sn>`, or with BUILT the word of its `Built in:` line."""
    try:
        text = Path(brief).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 1
    ship = brief_ship(text)
    found = brief_built(text) if built else "%s %s" % ship if ship else None
    if found is None:
        return NO_SHIP
    print(found)
    return 0


def main(argv):
    import argparse
    p = argparse.ArgumentParser(prog="shipqueue.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("queue")
    q.add_argument("doc")
    q.add_argument("--repo")
    q.add_argument("--dry-run", action="store_true")
    q.add_argument("--json", action="store_true")
    q.add_argument("--no-fetch", action="store_true")
    q.add_argument("--dispatch")
    q.add_argument("--pickup")
    q.add_argument("--step", action="append", default=[])
    q.add_argument("--skip", action="append", default=[])
    q.add_argument("--only", action="append")
    q.add_argument("--clear-picks", action="store_true")
    q.add_argument("--size-why")
    c = sub.add_parser("carry")
    c.add_argument("docfile")
    c.add_argument("step")
    st = sub.add_parser("step")
    st.add_argument("brief")
    st.add_argument("--built", action="store_true", help="the word of its Built in: line instead")
    nt = sub.add_parser("note")
    nt.add_argument("worktree")
    nt.add_argument("brief")
    nt.add_argument("--vendor", action="store_true")
    nt.add_argument("--ref", default=None, help="read the doc's carry notes at this commit")
    fi = sub.add_parser("fired")
    fi.add_argument("worktree")
    fi.add_argument("brief")
    fi.add_argument("--ref", default=None, help="read the doc at this commit, not the worktree's copy")
    wa = sub.add_parser("waits")
    wa.add_argument("worktree")
    wa.add_argument("brief")
    wa.add_argument("--ref", default=None, help="read the doc at this commit, not the worktree's copy")
    g = sub.add_parser("next-guard")
    g.add_argument("repo")
    g.add_argument("ref")
    g.add_argument("topic")
    g.add_argument("--ship", default="")
    g.add_argument("--started", default="")
    a = p.parse_args(argv)
    try:
        if a.cmd == "queue":
            return cmd_queue(a)
        if a.cmd == "carry":
            try:
                text = Path(a.docfile).read_text(encoding="utf-8", errors="replace")
            except OSError:
                return 1
            for n in carry_notes(text, a.step) + carry_files(a.docfile, a.step):
                print(n)
            return 0
        if a.cmd == "note":
            t = note(a.worktree, a.brief, a.vendor, a.ref)
            if t is None:
                return NO_SHIP
            print(t)
            return 0
        if a.cmd == "fired":
            t = fired(a.worktree, a.brief, a.ref)
            if t is None:
                return NO_SHIP
            sys.stdout.write(t)
            return 0
        if a.cmd == "waits":
            return cmd_waits(a.worktree, a.brief, a.ref)
        if a.cmd == "step":
            return cmd_step(a.brief, a.built)
        try:
            return cmd_next_guard(a.repo, a.ref, a.topic, a.ship, a.started)
        except Exception as e:   # cq: broad-except a crashed guard reads could-not-tell
            print("next-guard: %s" % e, file=sys.stderr)
            return NEXT_UNKNOWN
    except (shipforeign.Unread, shipforeign.Final) as e:
        print(e)
        return FAR_UNREAD if isinstance(e, shipforeign.Unread) else FAR_FINAL
    except Stop as e:
        print("dispatch --ship: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
