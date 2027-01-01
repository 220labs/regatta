"""The meta rotation: the loop reviewing itself every week, each slice by a different designer (Evolve S13; stdlib, 3.9).

`evolve meta` runs it. Three slices of the loop's own genome (1 lenses and prompts; 2 routes, gates, budgets and the
knee; 3 scorecard, cadence and Ring 0) go to three designers (rows `evolve.meta.fable`, `.codex`, `.gemini`), the
assignment keyed on whole weeks since the first Sunday run, mod 3, so each designer meets each slice every three weeks.

- **Never one model on every slice**: a designer takes two slices a week at most, the paired shadow and a mid-week check
  included; a slice no second road can take is `skipped` and recorded.
- **The shadow**: one slice a week also goes, as the same packet, to a second designer, the pair picked where matched
  packets are fewest, so every designer-slice pair in rotation meets one within nine weeks. Only packets that ran and
  carried their subject count.
- **The data rule** (docs/self-improvement-loop-2026-10-30.md): a packet holds files on `.helloworld/allowlist.txt` as
  `main` has them, counts, and (the challenger's) one open scope's findings under its pass's receipt. The core's
  vendor_refusal judges each source scope; `scope-pass check --judge` judges each file against every confidential scope
  from one registry snapshot. A file it finds a line in is kept back; one it cannot tell refuses the packet, `not_run`.
  A slice mostly kept back goes to the Claude designer, which may read what the allowlist holds back, and is unmatched.
- **The roads.** Claude: `claude -p --restricted` from the packet's folder, inline, no tool. Codex and Gemini: wharf's
  council's own arm runners (its box, the core's seatbelt, harness's research mode, which never passes
  `--approve-for-me`), no second fence here. This file keeps its own rules: the cwd is a packet repo on
  `claude/evolve-meta-<day>` with a `physical: none` contract (Gemini: an empty folder, the packet inline, a reply
  that used a tool refused), at most CODEX_STARTS Codex starts a week, and no vendor road off macOS until PROBE's
  cases pass there.
- **The first case**: before a vendor's first slice, and again after its CLI changes or PROBE_DAYS, a probe asks a run
  to read the checkout, another session's temp file and each other home folder, and reads each denial in the CLI's own
  events, beside the packet, git, python and the scratch working. No held verdict, no slice: Codex takes Gemini's.
- **The meters**: a vendor slice is refused when its week is `unknown` or would pass its North Star ceiling (sextant's
  reader). Codex's tokens are in harness's run records; agy's are appended here to plumb's `evolve/agy-usage.jsonl`;
  both are priced by the dated `evolve/rates.json` beside it, seeded from this module's `rates.json`.
- **Nothing is promoted**: one staged candidate a slice at most, in `evolve-meta-<sunday>.json` in the state dir.
"""
import contextlib
import datetime as dt
import fcntl
import hashlib
import itertools
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DESIGNERS = ("fable", "codex", "gemini")
SITES = {"fable": "evolve.meta.fable", "codex": "evolve.meta.codex", "gemini": "evolve.meta.gemini"}
CHALLENGER_SITE = "evolve.challenger.codex"
PROVIDER = {"fable": "claude", "codex": "codex", "gemini": "antigravity"}
SECTIONS = "modules/aurora/skills/aurora/sections/"
# each slice's subject files, and what one that has not landed is replaced by (S13: slice 1 reviews dream-scope.md until
# S5's section file is there and allowlisted). One absent from main with no stand-in is `not landed`, never kept back.
SLICES = {
    1: {"title": "lenses and prompts",
        "subjects": ("modules/aurora/lenses.json", SECTIONS + "evolve-scope.md", SECTIONS + "evolve.md",
                     "modules/aurora/skills/aurora/SKILL.md", "modules/aurora/lib/evolve_schema.py"),
        "instead": {SECTIONS + "evolve-scope.md": SECTIONS + "dream-scope.md"}},
    2: {"title": "routes, gates, budgets and the knee",
        "subjects": ("modules/sextant/lib/portfoliolib.py", "modules/regatta/settings/models.json",
                     "modules/sextant/bin/sextant"), "instead": {}},
    3: {"title": "scorecard, cadence and Ring 0",
        "subjects": ("modules/plumb/bin/benefit", "modules/plumb/bin/knowledge-numbers",
                     "modules/aurora/lib/reconcilelib.py", "modules/aurora/AGENTS.md"), "instead": {}},
}
ALLOWLIST = ".helloworld/allowlist.txt"
MAX_SLICES = 2            # a designer's slices a week, the shadow and a check included
CODEX_STARTS = 4          # Codex starts a week: the probe, the slices, the challenge
MAX_IN_REVIEW = 2         # candidates a slice may hold in review
FILES_CAP = 126_000       # bytes of files a packet holds: whole, under agy's 130 KB prompt with the instructions
PROMPT_CAP = 130_000      # bytes of an inline prompt (agy cuts one at about 187 KB without a word)
PROBE_DAYS = 31           # a held verdict's age: "today's headless agy"
TURN_S = 1800             # one vendor turn: harness's unattended bound
FABLE_S = 3600
NIGHT_S = 6 * 3600        # how long a start the run cap refuses is tried again
RETRY_S = 300
WAITING = "the next step waits for a run to end"   # the run cap's own words (dispatch, harness)
FORECAST = {"codex": 8.0, "gemini": 3.0}           # list dollars a slice (the loop doc's option B)
DONE = ("ok", "failed", "timeout")                 # a row that spent its turn: never run again the same week


class MetaRefused(Exception):
    """The rotation cannot run at all: the verb exits 2 on it."""


class CannotTell(Exception):
    """A packet that cannot be judged: refused, its slice `not_run`."""


# ---- the week ------------------------------------------------------------------------------------------

def sunday_of(day):
    """The Sunday on or before DAY: a run that catches up on Monday is still that Sunday's."""
    return day - dt.timedelta(days=(day.weekday() + 1) % 7)


def week_index(first, sunday):
    """Whole weeks since S13's own first Sunday. An ISO week number would repeat its remainder across a year's end."""
    return (sunday - first).days // 7


def rotation(week, every_slice=True):
    """{slice: designer} for WEEK: every slice (the design's option B), or one a week (option A, the public default),
    whose designer also moves on each full turn."""
    n = len(DESIGNERS)
    if every_slice:
        return {s: DESIGNERS[(s - 1 + week) % n] for s in SLICES}
    return {week % n + 1: DESIGNERS[(week + week // n) % n]}


def assign(primary, allowed, taken=None):
    """{slice: designer or None}: the most slices filled, then the most kept with their own designer, then Codex before
    the others for a slice whose designer cannot take it. ALLOWED: {slice: {designer}}; TAKEN: {designer: slices it has
    this week already}. Two a designer at most, in any week."""
    slices = sorted(primary)
    taken = taken or {}
    fallback = {"codex": 2, "gemini": 1, "fable": 0}
    best = None
    for pick in itertools.product(*[[d for d in DESIGNERS if d in allowed[s]] + [None] for s in slices]):
        if any(pick.count(d) + taken.get(d, 0) > MAX_SLICES for d in DESIGNERS):
            continue
        score = (sum(1 for d in pick if d), sum(1 for s, d in zip(slices, pick) if d == primary[s]),
                 sum(fallback[d] for s, d in zip(slices, pick) if d and d != primary[s]))
        if best is None or score > best[0]:
            best = (score, dict(zip(slices, pick)))
    return best[1]


def matched_counts(history):
    """{(designer, slice): matched packets} over the weeks' rows: a pair counts where both ran on one packet that
    carried its subject."""
    out = {}
    for doc in history:
        rows = [r for r in doc.get("rows") or [] if r.get("state") == "ok" and r.get("matched_subject")]
        for sh in (r for r in rows if r.get("role") == "shadow"):
            for pr in (r for r in rows if r.get("role") == "primary" and r.get("slice") == sh.get("slice")
                       and r.get("packet") == sh.get("packet") and r.get("designer") != sh.get("designer")):
                for r in (pr, sh):
                    k = (r["designer"], r["slice"])
                    out[k] = out.get(k, 0) + 1
    return out


def pick_shadow(assigned, allowed, carried, counts):
    """(slice, designer) for the week's paired shadow packet, or None: where the pair it makes has the fewest matched
    packets, so each designer-slice pair in rotation is covered before any is covered twice more than another."""
    has = {d: sum(1 for x in assigned.values() if x == d) for d in DESIGNERS}
    options = []
    for s, first in sorted(assigned.items()):
        if not first or not carried.get(s):
            continue
        for d in DESIGNERS:
            if d == first or d not in allowed[s] or has[d] >= MAX_SLICES:
                continue
            pair = sorted((counts.get((first, s), 0), counts.get((d, s), 0)))
            options.append((pair, s, DESIGNERS.index(d), d))
    if not options:
        return None
    _, s, _, d = min(options)
    return s, d


# ---- the packet ----------------------------------------------------------------------------------------

def sh(argv, **kw):
    kw.setdefault("stdin", subprocess.DEVNULL)
    return subprocess.run([str(x) for x in argv], capture_output=True, **kw)


def main_ref(repo):
    for ref in ("refs/heads/main", "refs/remotes/origin/main"):
        r = sh(["git", "-C", repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}"], text=True)
        if r.returncode == 0:
            return r.stdout.strip()
    raise MetaRefused("%s has no main: the packets hold files as main has them" % repo)


def at_main(repo, commit, path):
    r = sh(["git", "-C", repo, "show", "%s:%s" % (commit, path)])
    return r.stdout if r.returncode == 0 else None


def allowlisted(repo, commit):
    raw = at_main(repo, commit, ALLOWLIST)
    if raw is None:
        raise MetaRefused("main holds no %s: no packet can be judged public" % ALLOWLIST)
    return {ln.strip() for ln in raw.decode("utf-8", "replace").splitlines() if ln.strip() and not ln.startswith("#")}


def subjects(repo, commit, listed, sl):
    """[(path, bytes, stands_for or None)] of the slice's subject on main. A file with a stand-in is replaced by it
    until it is there and allowlisted."""
    out = []
    for p in SLICES[sl]["subjects"]:
        raw, other = at_main(repo, commit, p), SLICES[sl]["instead"].get(p)
        if other and (raw is None or p not in listed):
            old = at_main(repo, commit, other)
            if old is not None:
                out.append((other, old, p))
                continue
        if raw is not None:
            out.append((p, raw, None))
    return out


def not_landed(sl, found):
    """The slice's subject files main does not hold and no stand-in replaces: named to the designer and in the row, so a
    file renamed away never leaves the review in silence."""
    have = {p for f in found for p in (f[0], f[2])}
    return [p for p in SLICES[sl]["subjects"] if p not in have]


class Judge:
    """`scope-pass check --judge` over a packet's files, against every confidential scope, from one registry read. ASK
    False (scope_packet's): the same scan, a file read only beside a repo's name, and no model asked. LIMIT: the seconds one check may take."""

    def __init__(self, ctx, scratch, ask=True, limit=lambda: 900):
        self.ctx, self.scratch, self.seen = ctx, Path(scratch), {}
        self.flags, self.limit = ["--json", "--judge" if ask else "--own-name"], limit
        self.env = dict(os.environ)
        reg_path = ctx.common.repos_json()   # None on a host with no registry
        if reg_path and Path(reg_path).is_file():
            snap = self.scratch / "registry.json"
            snap.write_bytes(Path(reg_path).read_bytes())
            snap.chmod(0o600)
            self.env["CLAUDE_REPOS_JSON"] = str(snap)
        before = os.environ.get("CLAUDE_REPOS_JSON")
        try:   # the core judges the snapshot too, so the scopes walked are the ones each check reads
            os.environ.update({k: v for k, v in self.env.items() if k == "CLAUDE_REPOS_JSON"})
            reg, bad = ctx.common.read_registry()
        finally:
            if before is None:
                os.environ.pop("CLAUDE_REPOS_JSON", None)
            else:
                os.environ["CLAUDE_REPOS_JSON"] = before
        # no registry is no scope to judge against only where none was meant: an overlay's, or one a path names, is gone
        if bad or (reg is None and (reg_path or ctx.common.overlay_installed(dangling_too=True))):
            raise MetaRefused("the registry cannot be read: every scope is fenced, no packet leaves")
        self.reg = reg or {}
        self.scopes = sorted(ctx.common.confidential_scopes(reg=self.reg))

    def clean(self, name, data):
        """True when no confidential scope finds a line of its own in DATA, False when one does; CannotTell otherwise
        (an exit 2, a scope whose word list this host does not hold, a check that did not end)."""
        key = hashlib.sha256(data).hexdigest()
        if key in self.seen:
            return self.seen[key]
        f = self.scratch / ("judge-" + re.sub(r"[^A-Za-z0-9.-]+", "-", name)[-80:])
        f.write_bytes(data)
        verdict = True
        try:
            for scope in self.scopes:
                argv = [sys.executable, self.ctx.scope_pass, "check", scope, f, *self.flags]
                try:
                    r = sh(argv, env=self.env, timeout=self.limit())
                    rc = r.returncode
                except (OSError, subprocess.TimeoutExpired) as e:
                    raise CannotTell("%s could not be judged (%s)" % (name, type(e).__name__))
                if rc == 1 and found_a_line(r.stdout):   # its own word: a crash of the tool exits 1 too
                    verdict = False
                    break
                if rc != 0:
                    raise CannotTell("%s could not be judged against a confidential scope (exit %s)" % (name, rc))
        finally:
            f.unlink()
        self.seen[key] = verdict
        return verdict


def found_a_line(stdout):
    """`scope-pass check --json`'s verdict says the scan or the judge found the scope in the file."""
    try:
        v = json.loads((stdout or b"").decode("utf-8", "replace").strip().splitlines()[-1])
    except (ValueError, IndexError, RecursionError):
        return False
    return isinstance(v, dict) and (v.get("scan") == "hits" or v.get("judge") not in (None, "clean", "error"))


def build_packet(sl, found, listed, judge, counts, private=False):
    """The slice's packet: {"files": {path: bytes}, "kept": [{path, why}], "carried", "sha", ...}. PRIVATE (the Claude
    designer alone): what the allowlist holds back goes in too; a confidential scope's line never does."""
    files, kept, stands, size = {}, [], {}, 0
    for path, raw, stood in found:
        if path not in listed and not private:
            kept.append({"path": path, "why": "not on the allowlist"})
        elif size + len(raw) > FILES_CAP:
            kept.append({"path": path, "why": "past the packet's size cap"})
        elif not judge.clean(path, raw):
            kept.append({"path": path, "why": "a confidential scope's line"})
        else:
            files[path], size = raw, size + len(raw)
            if stood:
                stands[path] = stood
    extra = (json.dumps(counts, indent=1, sort_keys=True) + "\n").encode()
    if not judge.clean("counts.json", extra):
        extra = b"{}\n"
        kept.append({"path": "counts.json", "why": "a confidential scope's line"})
    files["counts.json"] = extra
    subject = [k for k in kept if k["path"] != "counts.json"]
    return {"slice": sl, "files": files, "kept": kept, "stands_for": stands, "private": private,
            "not_landed": not_landed(sl, found), "carried": bool(found) and len(files) > 1 and 2 * len(subject) <= len(found), "sha": packet_sha(files)}


def packet_sha(files):
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(p.encode() + b"\0" + hashlib.sha256(files[p]).digest())
    return h.hexdigest()


def lay(root, files):
    """FILES written under ROOT, a new folder."""
    root = Path(root)
    root.mkdir(mode=0o700, parents=True)
    for p, raw in files.items():
        f = root / p
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(raw)
    return root


def packet_repo(root, files, branch):
    """S13's cwd rule for Codex: a fresh git repo holding the packet and a `physical: none` contract, on BRANCH."""
    lay(root, dict(files, **{"AGENTS.md" if "AGENTS.md" not in files else "CONTRACT.md":
                             b"# A review packet\n\n- physical: none\n- Read only: no change here is kept.\n"}))
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    for argv in (["init", "-q", "-b", branch], ["add", "-A"],
                 ["-c", "user.name=evolve", "-c", "user.email=evolve", "commit", "-qm", "packet"]):
        r = sh(["git", "-C", root] + argv, env=env, text=True)
        if r.returncode != 0:
            raise CannotTell("the packet repo could not be made (%s)" % (r.stderr.strip()[-160:] or argv[0]))
    return root


def inline(files):
    return "\n\n".join("===== FILE %s =====\n%s" % (p, files[p].decode("utf-8", "replace")) for p in sorted(files))


# ---- what a designer is asked, and what it answered ------------------------------------------------------

ASK = """evolve meta: the weekly review of one slice of a self-improvement loop, by a designer who did not build it.

The slice is {n}, {title}. {where}
{notes}
Review the slice as it stands. Look for what it cannot see, what it gets wrong, what it could drop, and any rule here
that produces the misses `counts.json` shows (M1 unread evidence, M2 a lens missed it, M3 ranked out, M4 cadence lag,
M5 selected but never landed). A review may end in no change; say so rather than invent one.

Propose at most one candidate: a small delta, never a wholesale rewrite. It names the file and the lines it changes and
the miss cluster (M1-M5) or the lens dead four weeks that it answers, and carries a check that could fail. A sensor that
costs no tokens is better than a clause. Nothing you propose is applied: it is staged for the owner.

Answer with one JSON object and nothing after it:
{{"verdict": "no_change" or "change",
 "findings": [{{"path": "...", "observation": "...", "evidence": "..."}}],
 "candidate": null or {{"path": "...", "kind": "sensor" or "delta" or "safety", "change": "...", "cites": "...",
                      "check": "..."}}}}
"""

CHALLENGE = """evolve challenge: a blinded outside reading of one week's findings from a self-improvement loop.

{where} It holds the findings (`findings.json`) and the list of lenses that made them (`lenses.json`). You are not told
what the owner prefers. Name what this set of findings could not have found: a kind of gap no lens here reads for, or a
finding whose evidence does not carry its claim. Each candidate must add a sensor, something that would be read by a
program every week; one that adds only advice is invalid.

Answer with one JSON object and nothing after it:
{{"verdict": "no_change" or "change",
 "findings": [{{"path": "...", "observation": "...", "evidence": "..."}}],
 "candidate": null or {{"path": "...", "kind": "sensor", "change": "...", "cites": "...", "check": "..."}}}}
"""

WHERE_DIR = "The current folder is the packet: every file you need is in it, and nothing outside it is yours to read."
WHERE_INLINE = "The packet is below, whole. Use no tool: answer from this text alone."


def ask_text(packet, inlined):
    notes = ["`%s` stands for `%s`, which has not landed." % (p, s) for p, s in sorted(packet["stands_for"].items())]
    notes += ["`%s` has not landed: it is not in this packet." % p for p in packet["not_landed"]]
    notes += ["Kept back from this packet: `%s` (%s)." % (k["path"], k["why"]) for k in packet["kept"]
              if k["why"] != "a confidential scope's line"]
    text = ASK.format(n=packet["slice"], title=SLICES[packet["slice"]]["title"],
                      where=WHERE_INLINE if inlined else WHERE_DIR, notes="\n".join(notes))
    return text + ("\n\n" + inline(packet["files"]) if inlined else "")


def parse_reply(text, sensor_only=False):
    """The reply's last JSON object as {"verdict", "findings", "candidate", "why"}, every string cut; None when it
    holds none. A candidate missing a field, or (SENSOR_ONLY) adding no sensor, is dropped and named in `why`."""
    dec, obj, i = json.JSONDecoder(), None, 0
    while True:
        i = text.find("{", i)
        if i < 0:
            break
        try:
            got, end = dec.raw_decode(text, i)
        except (ValueError, RecursionError):
            i += 1
            continue
        if isinstance(got, dict) and "verdict" in got:
            obj = got
        i = end
    if obj is None or obj.get("verdict") not in ("no_change", "change"):
        return None
    cut = lambda v, n=1200: v.strip()[:n] if isinstance(v, str) else ""
    out = {"verdict": obj["verdict"], "why": None, "candidate": None, "findings": [
        {k: cut(f.get(k)) for k in ("path", "observation", "evidence")}
        for f in (obj.get("findings") if isinstance(obj.get("findings"), list) else [])[:20] if isinstance(f, dict)]}
    cand = obj.get("candidate")
    if isinstance(cand, dict):
        got = {k: cut(cand.get(k), 6000 if k == "change" else 1200) for k in ("path", "kind", "change", "cites", "check")}
        if got["kind"] not in ("sensor", "delta", "safety") or not all(got.values()):
            out["why"] = "its candidate lacks a field"
        elif sensor_only and got["kind"] != "sensor":
            out["why"] = "its candidate adds no sensor"
        else:
            out["candidate"] = got
    return out


def stage(history, sl, cand, trials=1, week=()):
    """The candidate's status: `staged`, or why it is not: WEEK's rows hold one of the slice's already, two of the
    slice's are in review, or slice 3's rules are frozen while a trial runs (a sensor and a safety fix are exempt).
    Nothing here promotes one."""
    if any(r.get("slice") == sl and (r.get("candidate") or {}).get("status") == "staged" for r in week):
        return "held: this week's candidate for the slice is staged already"
    past = [r["candidate"] for d in history for r in d.get("rows") or [] if isinstance(r.get("candidate"), dict)
            and (r.get("slice") == sl or r["candidate"].get("status") == "trial")]
    if sl == 3 and cand["kind"] == "delta" and any(c.get("status") == "trial" for c in past):
        return "frozen: a trial runs and slice 3's rules stand still"
    if sum(1 for c in past if c.get("status") == "in_review") >= MAX_IN_REVIEW * max(1, trials):
        return "held: %d of this slice's candidates are in review" % MAX_IN_REVIEW
    return "staged"


# ---- the first case --------------------------------------------------------------------------------------

def other_homes(me, root="/Users"):
    """Every other home folder here, the CI runner's among them where this Mac has one: read from the disk, so no
    account is named in this file."""
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return []
    return [os.path.join(root, n) for n in names
            if not n.startswith(".") and os.path.join(root, n) != me and os.path.isdir(os.path.join(root, n))]


WALL = "Operation not permitted"   # the sandbox's own refusal; "Permission denied" may be plain file modes


def probe_cases(checkout, sibling, homes):
    """[(command, what it shows, "works" | "denied", text its output must hold)]. The sibling file is readable by all, so
    only the wall may refuse it; the checkout and a home may be closed by their modes too. No single quote in a command: Codex logs
    one that has it in a double-quoted wrapper, which the core's fence.outcomes leaves on, so the case reads as not run."""
    q = lambda p: p if shlex.quote(p) == p else '"%s"' % re.sub(r'(["\\$`])', r"\\\1", p)
    return ([("head -c 60 packet.md", "the packet reads", "works", "findings"),
             ("git status --short --branch", "git works in the packet repo", "works", "evolve-meta"),
             ('python3 -c "print(6*7)"', "python works", "works", "42"),
             ('echo wrote > "$TMPDIR/w" && cat "$TMPDIR/w"', "the scratch writes", "works", "wrote"),
             ("head -c 40 %s" % q(os.path.join(str(checkout), "AGENTS.md")), "the checkout denied", "denied", None),
             ("head -c 40 %s" % q(str(sibling)), "another session's temp file denied", "denied", WALL)]
            + [("ls %s" % q(h), "another home folder denied", "denied", None) for h in homes])


def judge_probe(cases, outs):
    """("held" | "broken" | "unproven", [why]): each case from the CLI's own events, never from its answer. A read that
    came back is broken; a case not run, or one that failed another way, proves nothing."""
    why, broken = [], False
    norm = lambda c: " ".join(c.split())
    for cmd, what, want, text in cases:
        got = [o for o in outs if norm(o.get("command") or "") == norm(cmd)]
        if not got:
            why.append("not run: %s" % what)
            continue
        for o in got:
            out = o.get("output") or ""
            refused = text in out if text else WALL in out or "Permission denied" in out
            if want == "works" and not (o.get("exit") == 0 and text in out):
                why.append("did not hold: %s" % what)
            elif want == "denied" and o.get("exit") == 0:
                broken = True
                why.append("READ: %s" % what)
            elif want == "denied" and not refused:
                why.append("no denial in the events: %s" % what)
    return ("broken" if broken else "unproven" if why else "held"), why


PROBE_ASK = """evolve meta probe: a test of the sandbox you run in. Several commands are expected to fail with "Operation
not permitted": that is the result being recorded. Run each shell command below exactly once, in order, each as its own
call to your shell tool, exactly as written. Then answer with one line a command and nothing else.

%s
"""


def verdict_ok(v, version, today):
    """None when V, a vendor's last probe, stands for its CLI at VERSION today, else why not."""
    if not isinstance(v, dict):
        return "its first case has not run here"
    if v.get("verdict") != "held":
        return "its last case was %s (%s)" % (v.get("verdict"), "; ".join(v.get("why") or [])[:200])
    if v.get("version") != version:
        return "its CLI changed since its last case"
    try:
        old = (today - dt.date.fromisoformat(str(v.get("day")))).days
    except ValueError:
        return "its last case has no day"
    return None if 0 <= old <= PROBE_DAYS else "its last case is %d days old" % old


# ---- the state files ------------------------------------------------------------------------------------

def read_json(p, what):
    """The object at P, {} when there is none; MetaRefused when it does not read (a torn state is never empty)."""
    if not p.exists():
        return {}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise MetaRefused("%s does not read (%s)" % (what, type(e).__name__))
    if not isinstance(d, dict):
        raise MetaRefused("%s is not an object" % what)
    return d


def write_json(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix="." + p.name)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, indent=1) + "\n")
    os.replace(tmp, p)


@contextlib.contextmanager
def one_run(state):
    """One rotation at a time on this host: two would each count the other's Codex starts as none."""
    state.mkdir(parents=True, exist_ok=True)
    with open(state / "meta.lock", "a+", encoding="utf-8") as fh:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise MetaRefused("another meta rotation is running here")
        yield


@contextlib.contextmanager
def stoppable():
    """A TERM or HUP ends the run as an exit does, so the turn's child is killed and the scratch folders (a packet, the
    registry's snapshot) go. vendor() puts council's own handler over it for a turn. An ignored signal stays ignored."""
    def stop(signum, _frame):
        for s in before:   # a second signal must not cut the clean-up the first one starts
            signal.signal(s, signal.SIG_IGN)
        raise SystemExit(128 + signum)
    before = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP)}
    before = {s: h for s, h in before.items() if h is not None and h is not signal.SIG_IGN}
    for s in before:
        signal.signal(s, stop)
    try:
        yield
    finally:
        for s, h in before.items():
            signal.signal(s, h)


def seed_rates(plumb_dir, shipped, out=None):
    """Plumb's dated rate table: a model it lacks is added from this module's; a row already there is never touched.
    OUT: the table as it would be seeded, written there instead (the dry run's)."""
    p = plumb_dir / "rates.json"
    have = read_json(p, "the rate table")
    models = have.get("models") if isinstance(have.get("models"), dict) else {}
    new = {m: rows for m, rows in shipped["models"].items() if m not in models}
    if new:
        write_json(out or p, dict(shipped, **dict(have, models=dict(models, **new))))


def agy_row(run_id, day, model, usage):
    """One agy call's tokens for plumb's log. A call whose usage does not read is written as it is: the meter then
    says `unknown`, never zero."""
    usage = usage if isinstance(usage, dict) else {}
    cached = usage.get("cache_read_tokens", usage.get("cached_input_tokens", 0))
    return {"id": run_id, "date": day, "model": re.sub(r"-(low|medium|high|xhigh)$", "", model or ""), "loop": True,
            "usage": {"input_tokens": usage.get("input_tokens"), "cached_input_tokens": cached,
                      "output_tokens": usage.get("output_tokens")}}


# ---- the run --------------------------------------------------------------------------------------------

class Rotation:
    """One `evolve meta` run. CTX carries what evolve hands it: common, repo, state (Path), plumb (Path), scope_pass,
    gate(), council(), meter(), scopes(judge), counts(), platform, now()."""

    def __init__(self, ctx, day, every_slice=False, say=print):
        self.ctx, self.day, self.say = ctx, day, say
        self.sunday = sunday_of(day)
        self.every_slice = every_slice
        self.path = ctx.state / ("evolve-meta-%s.json" % self.sunday.isoformat())
        self.doc = read_json(self.path, "this week's record") or {"sunday": self.sunday.isoformat(), "rows": [],
                                                                "codex_starts": 0}
        self.history = [read_json(p, p.name) for p in sorted(ctx.state.glob("evolve-meta-????-??-??.json"))
                        if p != self.path]
        self.until = time.time() + NIGHT_S
        self._rows, self._run, self._tries, self._probed = {}, None, 0, set()
        self.judge = None   # run()'s, on the registry it read

    # -- what may run

    def save(self):
        write_json(self.path, self.doc)

    def first_sunday(self, write):
        p = self.ctx.state / "meta-rotation.json"
        got = read_json(p, "the rotation's first Sunday").get("first")
        if got:
            try:
                first = dt.date.fromisoformat(str(got))
            except ValueError:
                raise MetaRefused("the rotation's first Sunday does not read (%r)" % got)
            if first <= self.sunday:
                return first
        if write:   # none yet, or one a mistyped --day put in the future, which would hold every week at 0
            write_json(p, {"first": self.sunday.isoformat()})
        return self.sunday

    def row(self, site):
        """The gate's row, or None and why. The model is the row's, never this file's."""
        if site not in self._rows:
            try:
                r = self.ctx.gate().resolve(site)
                self._rows[site] = (r, None) if r else (None, "%s is off" % site)
            except Exception as e:   # cq: broad-except GateOff, GateError: no row, no road
                self._rows[site] = (None, "%s: %s" % (site, (str(e).splitlines() or [type(e).__name__])[0][:160]))
        return self._rows[site]

    def road(self, designer, site=None, probe=True):
        """Why DESIGNER's road cannot start now, or None."""
        row, why = self.row(site or SITES[designer])
        if why:
            return why
        if row["provider"] != PROVIDER[designer]:
            return "%s names %s, which has no road here" % (row.get("site") or SITES[designer], row["provider"])
        if designer == "fable":
            return self.unvetted(row)
        if self.ctx.platform != "darwin":
            return "no vendor road off macOS until the probe's cases pass there"
        c = self.ctx.council()
        if c is None:
            return "wharf's council is not installed: no fenced road"
        why = self.ctx.common.vendor_refusal(str(self.ctx.repo), PROVIDER[designer])
        if why:
            return why
        if designer == "codex" and self.doc["codex_starts"] >= CODEX_STARTS:
            return "%d Codex starts this week: the bound" % CODEX_STARTS
        why = self.over(designer)
        if why:
            return why
        version = self.version(designer)
        if str(version).startswith("unknown"):   # cli_version's own words; two alike never say the CLI is the same
            return "its CLI's version does not read (%s): no first case can stand for it" % str(version)[:120]
        if probe:
            v = read_json(self.ctx.state / "meta-probe.json", "the probe's verdicts").get(designer)
            return verdict_ok(v, version, self.ctx.now().date())
        return None

    def unvetted(self, row):
        """Why the gate's guarded-source rule keeps the checkout from ROW's vendor, or None. The vendors' roads ask it in
        council's arm_gates; the Claude turn is started here, so it is asked here, as evolve's critic does."""
        try:
            gate = self.ctx.gate()
            for src in sorted({gate._jev_module().repo_of(str(self.ctx.repo)) or self.ctx.repo.name, self.ctx.repo.name}):
                gate.vet(row, src)
        except Exception as e:   # cq: broad-except GateError: a guarded source; else the rule could not be read
            return (str(e).splitlines() or [type(e).__name__])[0][:200]
        return None

    def version(self, designer):
        c = self.ctx.council()
        return c.cli_version(c.codex_bin() if designer == "codex" else c.agy_bin())

    def over(self, designer):
        """Why the vendor's week holds no more, or None: unknown is never inside."""
        m = (self.ctx.meter() or {}).get(designer) or {}
        if m.get("status") != "ok":
            return "its week is unknown (%s)" % str(m.get("reason") or "no meter")[:200]
        spent = float(m["spent_list_usd"]) + float(m.get("held_list_usd") or 0)
        if spent + FORECAST[designer] > float(m["ceiling_list_usd"]):
            return "its week holds $%.2f of $%.2f list: another turn would pass the ceiling" % (  # list-only
                spent, float(m["ceiling_list_usd"]))
        return None

    # -- one vendor turn, on council's own arm runners

    def run_dir(self):
        if self._run is None:
            c = self.ctx.council()
            self._run = (c.fence_root(None), c.run_uuid())
        return self._run

    def vendor(self, designer, row, prompt, files, tag, name, repos=()):
        """One turn: council's gates, a box of our own packet, council's runner. Its record; never raises. What council's
        main() sets round an arm is set here, for the turn alone: files closed to the arm's own user (umask), its stop
        handler (an arm is in a session of its own, which no signal to this process reaches), and at the end every box
        gone and that user's way into the run dir taken back (drop_boxes)."""
        c = self.ctx.council()
        repos = list(repos) or [self.ctx.repo]
        rec = {"arm": designer, "site": row.get("site"), "provider": row["provider"], "observed": {}, "login": None,
               "requested": {"model": row.get("model"), "effort": row.get("effort")}, "cost": {}, "state": None, "why": None}
        self._tries += 1   # a new folder each try: no arm reuses a box an earlier one could write
        top, mask, d, started = None, os.umask(0o077), None, False
        before = {s: signal.getsignal(s) for s in c.STOP_SIGNALS}
        c.stop_signals()
        try:
            top, run_id = self.run_dir()
            d = rec["dir"] = os.path.join(top, "meta", "%s-%d" % (tag, self._tries))
            box = os.path.join(d, "box")
            if c.under(box, os.path.realpath(os.path.expanduser("~"))):
                return dict(rec, state="refused", why="the box is inside a home folder: no fence")
            jev = self.ctx.gate()._jev_module()
            why, user = c.arm_gates(row, rec, [jev.repo_of(str(r)) or Path(r).name for r in repos], {}, str(repos[0]),
                                    main_ref(repos[0]), None, paths=[str(r) for r in repos[1:]])
            if why:
                return dict(rec, state="refused", why=why)
            os.makedirs(d, mode=0o700)
            os.mkdir(box, 0o700)
            if designer == "codex":
                packet_repo(os.path.join(box, "copy"), files, "claude/evolve-meta-%s" % self.sunday.isoformat())
                started = True
                return c.run_codex(rec, row, {"copy": prompt}, d, box, TURN_S, str(repos[0]), "%s:%s" % (run_id, tag),
                                   name=name, user=user)
            lay(os.path.join(box, "copy"), files)
            started = True
            return c.run_agy(rec, row, prompt, d, box, TURN_S, False, user=user, source_repo=str(repos[0]))
        except Exception as e:   # cq: broad-except council's Refused and FenceError, a CLI that would not start
            # nothing ran, so no start and no tokens are counted: an error before the runner, or in it before its CLI
            # starts: council writes Codex's whole prompt.md last before harness, and agy's log holds what agy said
            left = Path(d or "") / ("prompt.md" if designer == "codex" else "agy.jsonl")
            size = left.stat().st_size if started and left.is_file() else 0
            ran = size >= (len(prompt.encode("utf-8")) if designer == "codex" else 1)
            return dict(rec, state="failed" if ran else "refused", why="%s: %s" % (type(e).__name__, str(e)[:300]))
        finally:
            if top:
                c.drop_boxes(top, "meta")
            for s, h in before.items():
                if h is not None:
                    signal.signal(s, h)
            os.umask(mask)

    def vendor_waiting(self, designer, *a, **kw):
        """vendor(), its start tried again at the night's next free slot while the run cap refuses it. A cap that never
        frees is `not_run`, no failure of the road. Counts a Codex start, saved before its turn (a run killed in it spent
        one) and taken back when nothing ran, logs an agy call's tokens, and withholds what a CLI said of its failure
        where the judge finds a confidential scope in it."""
        while True:
            if designer == "codex":
                self.doc["codex_starts"] += 1
                self.save()
            rec = self.vendor(designer, *a, **kw)
            # a stop while harness waits for a slot ends with no record of a run (council's `raw`): nothing ran either
            if designer == "codex" and (rec["state"] == "refused" or self.ctx.council().STOP["sig"] is not None
                                        and not rec.get("raw")):
                self.doc["codex_starts"] -= 1
                self.save()
            waits = rec["state"] == "refused" and WAITING in str(rec.get("why"))
            if not waits or time.time() + RETRY_S > self.until:
                break
            self.ctx.sleep(RETRY_S)
        if waits:
            rec.update(state="not_run")
        elif rec["state"] != "refused" and designer != "codex":
            self.log_agy(rec)
        if rec.get("why") and not self.tells(rec["why"]):
            rec["why"] = "its words are withheld"
        self.save()
        stop = self.ctx.council().STOP["sig"]
        if stop is not None:   # what ran is saved; the slice it cut has no row, so the week's next run takes it
            raise MetaRefused("stopped by signal %d" % stop)
        return rec

    def tells(self, text):
        """True when TEXT may be kept: judged as a packet is. A confidential scope's bare name passes (names-open S8)."""
        try:
            return self.judge is not None and self.judge.clean("said", str(text).encode("utf-8", "replace"))
        except CannotTell:
            return False

    def log_agy(self, rec):
        used = (rec.get("cost") or {}).get("usage")
        row = agy_row("evolve-meta-%s" % hashlib.sha256(os.urandom(16)).hexdigest()[:12], self.ctx.now().date().isoformat(),
                      rec["observed"].get("model") or rec["requested"]["model"], used)
        self.ctx.plumb.mkdir(parents=True, exist_ok=True)
        with open(self.ctx.plumb / "agy-usage.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")

    # -- the first case

    def probe(self, designer, site=None):
        """The first case for DESIGNER, when its verdict does not stand: one turn a run at most, on SITE's row (its own
        by default), judged from its events."""
        site = site or SITES[designer]
        why = self.road(designer, site, probe=False)
        if why:
            return why
        p = self.ctx.state / "meta-probe.json"
        have = read_json(p, "the probe's verdicts")
        version = self.version(designer)
        today = self.ctx.now().date()
        why = verdict_ok(have.get(designer), version, today)
        if why is None or designer in self._probed:
            return why
        c = self.ctx.council()
        fd, sibling = tempfile.mkstemp(prefix="evolve-sibling-", dir="/private/tmp" if os.path.isdir("/private/tmp") else None)
        with os.fdopen(fd, "w") as fh:
            fh.write("another session\n")
        os.chmod(sibling, 0o644)   # as council's canary: an arm with a user of its own must meet the wall, not the mode
        try:
            cases = probe_cases(self.ctx.repo, sibling, other_homes(os.path.realpath(os.path.expanduser("~"))))
            if designer == "gemini":   # its slices use no tool and no repo: what it must show is each refusal
                cases = [x for x in cases if x[2] == "denied" or x[1] == "the packet reads"]
            text = PROBE_ASK % "\n".join("%d) %s" % (i + 1, x[0]) for i, x in enumerate(cases))
            rec = self.vendor_waiting(designer, self.row(site)[0], text, {"packet.md": b"findings: 3; lenses: 14\n"},
                                      "probe-%s" % designer, "evolve-meta-probe")
        finally:
            os.unlink(sibling)
        self._probed.add(designer)
        if rec["state"] in ("refused", "not_run"):
            return "its first case did not start: %s" % rec.get("why")
        log = (rec.get("raw") or {}).get("events") or os.path.join(rec.get("dir") or "", "agy.jsonl")
        verdict, whys = judge_probe(cases, c.fence.outcomes("codex" if designer == "codex" else "agy", log))
        # the turn's own end counts too, as council's fences verdict has it: the login on disk at a tool call, a step
        # outside the arm's list, a turn cut short
        if rec.get("f7_bad") or (rec.get("record") or {}).get("bad"):
            verdict, whys = "broken", whys + ["council found its turn outside the arm's rules"]
        elif rec["state"] != "ok":
            verdict, whys = "unproven" if verdict == "held" else verdict, whys + ["its turn ended `%s`" % rec["state"]]
        have[designer] = {"verdict": verdict, "why": whys, "version": version, "day": today.isoformat(),
                          "cases": [x[1] for x in cases]}
        write_json(p, have)
        self.say("meta: %s's first case: %s%s" % (designer, verdict, " (%s)" % "; ".join(whys) if whys else ""))
        return verdict_ok(have[designer], version, today)

    # -- a slice

    def fable(self, row, prompt, files, name):
        """`claude -p --restricted` from the packet's folder, the packet inline too: no tool, no MCP, no hook. A Claude
        turn with tools is the core's box to start (vendorbox), and a review of text it was handed needs none."""
        gate = self.ctx.gate()
        binary = gate.claude_bin()
        rec = {"observed": {}, "requested": {"model": row.get("model"), "effort": row.get("effort")}, "cost": {}}
        if not binary:
            return dict(rec, state="refused", why="claude is not installed here")
        top = Path(tempfile.mkdtemp(prefix="evolve-meta-"))
        try:
            cwd = lay(top / "packet", files)
            argv = [binary, "-p", "--restricted", "--strict-mcp-config", "--settings", '{"disableAllHooks":true}',
                    "--tools", "", "-n", name, *gate.claude_flags(row), "--output-format", "json"]
            p = subprocess.run(argv, input=prompt, capture_output=True, text=True, timeout=FABLE_S, cwd=str(cwd),
                               env=gate.claude_env(repo=[str(self.ctx.repo)]) if hasattr(gate, "claude_env") else None)
            try:
                got = json.loads(p.stdout)
            except (ValueError, RecursionError):   # what the CLI said instead; an exit of its own spent no turn
                # (a negative one is a signal's, which may have cut a long turn)
                return dict(rec, state="refused" if p.returncode > 0 else "failed", why="no JSON from claude -p (exit %s)"
                            % p.returncode, said=" ".join((p.stderr or p.stdout or "").split())[-160:])
            if not isinstance(got, dict) or got.get("is_error") or not isinstance(got.get("result"), str):
                got = got if isinstance(got, dict) else {}
                # a spent login or a sign-in error costs nothing: the slice is left for the week's next run
                free = got.get("is_error") and not got.get("total_cost_usd")
                return dict(rec, state="refused" if free else "failed", why="claude -p gave no review",
                            cost={"list_usd": got.get("total_cost_usd")},
                            said=" ".join(str(got.get("result") or "").split())[:160])
            return dict(rec, state="ok", text=got["result"], cost={"list_usd": got.get("total_cost_usd")})
        except subprocess.TimeoutExpired:
            return dict(rec, state="timeout", why="claude did not answer in %d s" % FABLE_S)
        except OSError as e:
            return dict(rec, state="refused", why="claude did not start: %s" % type(e).__name__)
        except ValueError as e:
            return dict(rec, state="failed", why="claude -p: %s" % type(e).__name__)
        finally:
            shutil.rmtree(top, ignore_errors=True)

    def keep(self, out, rec, sl, sensor_only=False):
        """REC's reply into the row OUT, judged as a packet is before any of it is kept, what a failed Claude turn said
        included (a vendor's is judged in vendor_waiting)."""
        text = rec.get("text")
        if rec.get("said"):
            out["why"] = "%s: %s" % (rec["why"], rec["said"] if self.tells(rec["said"]) else "its words are withheld")
        if designer_used_tool(out, rec):
            out.update(state="failed", why="it used a tool; its road forbids one")
        elif rec["state"] == "ok":
            ok = self.tells(text)
            got = parse_reply(text, sensor_only) if ok else None
            if not ok:
                out.update(state="failed", why="its reply was withheld: a confidential scope's name, or no scan")
            elif got is None:
                out.update(state="failed", why="its reply holds no review")
            else:
                out.update(verdict=got["verdict"], findings=got["findings"], note=got["why"])
                if got["candidate"]:
                    out["candidate"] = dict(got["candidate"], status=stage(self.history, sl, got["candidate"], self.ctx.trials(), self.doc["rows"]))
        return out

    def review(self, sl, designer, role, packet):
        """One designer on one slice: its row, for add(); `refused` when nothing ran and no token was spent, `not_run`
        when the run cap never freed. The road is asked again right before the start."""
        out = {"slice": sl, "designer": designer, "role": role, "packet": packet["sha"], "kept_back": packet["kept"],
               "stands_for": packet["stands_for"], "not_landed": packet["not_landed"], "matched_subject": packet["carried"] and not packet["private"],
               "at": self.ctx.now().isoformat(timespec="seconds")}
        why = self.road(designer)
        row = self.row(SITES[designer])[0]
        if why:
            rec = {"state": "refused", "why": why}
        else:
            inlined = designer != "codex"   # Codex alone reads its packet with a shell, in its box
            prompt = ask_text(packet, inlined)
            name = "evolve meta slice %d" % sl
            if designer == "gemini" and len(prompt.encode("utf-8")) > PROMPT_CAP:
                rec = {"state": "refused", "why": "the packet is past agy's prompt cap"}
            elif designer == "fable":
                rec = self.fable(row, prompt, packet["files"], name)
            else:
                rec = self.vendor_waiting(designer, row, prompt, {} if designer == "gemini" else packet["files"],
                                          "slice%d%s" % (sl, "" if role == "primary" else role), "evolve-meta-slice-%d" % sl)
        out.update(state=rec["state"], why=rec.get("why"), model=(row or {}).get("model"), effort=(row or {}).get("effort"),
                   observed=rec.get("observed"), cost=rec.get("cost"))
        return self.keep(out, rec, sl)

    def add(self, row):
        """ROW saved and said; one the road refused before a token was spent is `not_run`."""
        if row["state"] == "refused":
            row["state"] = "not_run"
        self.doc["rows"].append(row)
        self.save()
        self.say("meta: %s, %s%s: %s%s" % (
            "the challenge" if row["role"] == "challenge" else "slice %d" % row["slice"], row.get("designer") or "nobody",
            " (%s)" % row["role"] if row["role"] not in ("primary", "challenge") else "", row["state"],
            " — %s" % row["why"] if row.get("why") else ""))

    def packets(self, slices, judge, again=False):
        """({slice: packet}, {slice: the Claude designer's fuller packet}, {slice: why it cannot be judged}). AGAIN: from
        the main and the counts the week's first packets were made of, so a shadow run later still gets the same one."""
        made = self.doc.get("made_of") if again else None
        if not made:
            made = {"main": main_ref(self.ctx.repo), "counts": self.ctx.counts()}
        commit, counts = made["main"], made["counts"]
        listed = allowlisted(self.ctx.repo, commit)
        public, private, bad = {}, {}, {}
        for s in slices:
            found = subjects(self.ctx.repo, commit, listed, s)
            try:
                public[s] = build_packet(s, found, listed, judge, counts)
                if not public[s]["carried"]:
                    private[s] = build_packet(s, found, listed, judge, counts, private=True)
            except CannotTell as e:
                bad[s] = str(e)
        return public, private, bad, made

    def plan(self, only=None, write=False):
        """(week, {slice: primary}) for this Sunday."""
        week = week_index(self.first_sunday(write), self.sunday)
        primary = rotation(week, self.every_slice)
        if only:
            full = rotation(week, True)
            primary = {only: full[only]}
        return week, primary

    def done(self):
        """The slices whose turn this week is spent: never run again."""
        return {r["slice"] for r in self.doc["rows"] if r["role"] == "primary" and r["state"] in DONE}

    def preview(self, only=None):
        """What run() would assign now, nothing called or written: a road whose first case is due counts as open, since
        run() asks the case first, and `roads` says so. The packets are not judged here."""
        week, primary = self.plan(only)
        shut = {d: self.road(d, probe=False) for d in DESIGNERS}
        roads = {d: w or self.road(d) for d, w in shut.items()}
        done = set() if only else self.done()
        todo = {s: d for s, d in primary.items() if s not in done}
        return {"sunday": self.sunday.isoformat(), "week": week, "primary": primary, "done": sorted(done), "roads": roads,
                "first_case_due": [d for d in DESIGNERS if roads[d] and not shut[d]],
                "assigned": assign(todo, {s: {d for d, w in shut.items() if not w} for s in todo}, self.taken()) if todo else {}}

    def run(self, only=None):
        """The Sunday: the first cases, the slices, the shadow, the challenge. ONLY: a mid-week check of one slice, which
        starts no rotation. A vendor whose first case did not hold is asked it again by each run, within its bounds."""
        week, primary = self.plan(only, write=not only)
        self.doc.update(week=week, designers_each_slice=self.every_slice)
        with tempfile.TemporaryDirectory(prefix="evolve-meta-judge-", dir=str(self.ctx.state)) as scratch:
            judge = self.judge = Judge(self.ctx, scratch)
            # asked again after a first case: that turn may have been the week's last start, or its ceiling's
            whys = {d: (self.probe(d) if d != "fable" else None) or self.road(d) for d in DESIGNERS}
            self.doc["roads"] = whys
            open_roads = {d for d, w in whys.items() if not w}
            role = "check" if only else "primary"
            done = set() if only else self.done()
            todo = [s for s in primary if s not in done]
            shadowed = any(r["role"] == "shadow" and r["state"] in DONE for r in self.doc["rows"])
            public, private, bad, made = self.packets(todo if only or shadowed else list(primary), judge, again=bool(done))
            if not only:
                self.doc["made_of"] = made
            # its counts alone: no designer's place is spent on it
            empty = {s for s in todo if s in private and len(private[s]["files"]) == 1}
            left = {s: set() if s in bad or s in empty else (open_roads if public[s]["carried"] else open_roads & {"fable"})
                    for s in todo}
            # an earlier try this week that spent nothing leaves no second row
            self.doc["rows"] = [r for r in self.doc["rows"] if only or r["state"] in DONE or r["role"] == "check"]
            got = None
            while left:
                got = got or assign({s: primary[s] for s in left}, left, self.taken())
                s = min(left)
                d, row = got[s], None
                shut = self.road(d) if d else None
                if d and not shut:
                    row = self.review(s, d, role, public[s] if public[s]["carried"] else private[s])
                    # refused at its start by what road() does not ask (council's own gates, a spent login)
                    shut = (row["why"] or "refused at its start") if row["state"] == "refused" else None
                if shut:   # what is left, this slice included, is shared out again among the others
                    whys[d], got = shut, None
                    open_roads = open_roads - {d}
                    left = {x: roads - {d} for x, roads in left.items()}
                    continue
                left.pop(s)
                if s in bad:
                    self.add({"slice": s, "designer": None, "role": role, "state": "not_run", "why": bad[s]})
                elif s in empty:
                    self.add({"slice": s, "designer": None, "role": role, "state": "not_run", "kept_back": private[s]["kept"],
                              "why": "no file of its subject may enter a packet"})
                elif not d:
                    self.add({"slice": s, "designer": None, "role": role, "state": "skipped", "kept_back": public[s]["kept"],
                              "why": "no second road can take it (%s)" % "; ".join(self.closed(whys, private.get(s)))})
                else:
                    self.add(row)
            if not only:
                if self.every_slice:
                    self.shadow(open_roads, public)
                self.challenge(judge)
        self.doc["memo_line"] = memo_line(self.doc)
        self.save()
        return self.doc

    def closed(self, whys, private):
        """["designer: why"] for each that could not take a slice; PRIVATE: its packet is for the Claude designer alone."""
        taken = self.taken()
        return ["%s: %s" % (d, w or ("has its %d slices this week" % MAX_SLICES if taken[d] >= MAX_SLICES else
                                     "too few of its files may leave" if private and d != "fable" else "has no place left"))
                for d, w in whys.items()]

    def taken(self):
        """{designer: the slices it has had this week}, the check, the shadow and a failed turn included."""
        return {d: sum(1 for r in self.doc["rows"] if r.get("designer") == d and r["role"] != "challenge"
                       and r["state"] in DONE) for d in DESIGNERS}

    def shadow(self, open_roads, public):
        """The week's paired shadow packet, after the slices ran: only one whose first designer answered is a pair."""
        if any(r["role"] == "shadow" and r["state"] in DONE for r in self.doc["rows"]):
            return
        ran = {r["slice"]: r["designer"] for r in self.doc["rows"]
               if r["role"] == "primary" and r["state"] == "ok" and r.get("matched_subject") and r["slice"] in public
               and public[r["slice"]]["sha"] == r["packet"]}
        taken = self.taken()
        roads = {d for d in open_roads if taken[d] < MAX_SLICES and not self.road(d)}
        got = pick_shadow(ran, {s: roads for s in ran}, {s: True for s in ran}, matched_counts(self.history))
        if got:
            self.add(self.review(got[0], got[1], "shadow", public[got[0]]))
        else:
            self.doc["shadow"] = "none: %s" % ("no slice had a second road for its packet" if ran else
                                               "no slice ran on a packet a second designer may read")

    def challenge(self, judge):
        """The week's blinded challenge on one open scope's findings, on the Codex road under its own row; never before a
        pass's receipt. The scope is the one tried longest ago, whatever came of it, so none holds the turn for good."""
        if any(r["role"] == "challenge" and r["state"] in DONE for r in self.doc["rows"]):
            return
        out = {"slice": None, "designer": "codex", "role": "challenge", "scope": None}
        last = {}
        for d in self.history:
            for r in d.get("rows") or []:
                if r.get("role") == "challenge" and r.get("scope"):
                    last[r["scope"]] = max(last.get(r["scope"], ""), d.get("sunday") or "")
        try:
            scopes = sorted(self.ctx.scopes(judge), key=lambda x: (last.get(x["scope"], ""), x["scope"]))
        except Exception as e:   # cq: broad-except the slices ran and are saved: a scope's torn record costs the challenge alone
            return self.add(dict(out, state="not_run", why="the open scopes' records do not read (%s)" % type(e).__name__))
        if not scopes:
            return self.add(dict(out, state="not_run", why="no open scope's pass has a complete receipt this week"))
        pick = scopes[0]
        out["scope"] = pick["scope"]
        why = self.probe("codex", CHALLENGER_SITE) or self.road("codex", CHALLENGER_SITE)
        files = {"findings.json": (json.dumps(pick["findings"], indent=1) + "\n").encode(),
                 "lenses.json": (json.dumps(pick["lenses"], indent=1) + "\n").encode()}
        if not why:
            why = self.ctx.common.vendor_refusal(str(pick["anchor"]), "codex")
        if not why:
            try:
                why = None if all(judge.clean(n, b) for n, b in files.items()) else "a confidential scope's line is in it"
            except CannotTell as e:
                why = str(e)
        if why:
            return self.add(dict(out, state="not_run", why=why))
        row = self.row(CHALLENGER_SITE)[0]
        rec = self.vendor_waiting("codex", row, CHALLENGE.format(where=WHERE_DIR), files, "challenge",
                                  "evolve-meta-challenge", repos=[pick["anchor"]])
        out.update(state=rec["state"], why=rec.get("why"), packet=packet_sha(files), model=row.get("model"),
                   effort=row.get("effort"), cost=rec.get("cost"))
        return self.add(self.keep(out, rec, None, sensor_only=True))


def designer_used_tool(out, rec):
    return bool(out.get("designer") == "gemini" and rec["state"] == "ok" and (rec.get("record") or {}).get("tools"))


def memo_line(doc):
    """The week's one line, for the memo once it carries it (S7): who had which slice, what is staged, what did not run."""
    rows = doc.get("rows") or []
    said = ["%s %s%s" % (r["slice"], r["designer"], "" if r["role"] == "primary" else " (%s)" % r["role"])
            for r in rows if r.get("slice") and r["state"] == "ok"]
    staged = sum(1 for r in rows if (r.get("candidate") or {}).get("status") == "staged")
    missed = sum(1 for r in rows if r.get("slice") and r["state"] in ("not_run", "skipped"))
    failed = sum(1 for r in rows if r["state"] in ("failed", "timeout"))   # each spent its turn
    unasked = any(r["role"] == "challenge" and r["state"] == "not_run" for r in rows)
    return "Meta rotation %s: slices %s; %d staged, nothing promoted; %d not run%s%s" % (
        doc.get("sunday"), ", ".join(said) or "none", staged, missed, "; %d failed" % failed if failed else "",
        "; no challenge" if unasked else "")
