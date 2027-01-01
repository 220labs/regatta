"""The Evolve cycle barrier, receipt verifier, action_id reconciler, and rule-only router (Evolve S6; stdlib, 3.9).

Orchestrated by `evolve reconcile`:
  1. Reads the scope registry once (`common.read_registry()`); fails closed on a torn registry.
  2. Verifies each scope's pass receipt (`complete | quiet | held | failed | not_due`):
     - confidential scopes verified through `scope-pass receipt <scope>` (exact-byte SHA-256 + judge_rev),
       using `common.scope_marker(scope)` for stored receipts, manifests, upstream findings and `action_id`,
       and naming the scope directly in barrier and candidate status summaries (names-open S8);
     - `quiet` receipts verified against `<state>/manifests/<scope>.json` (`quiet_ok: true`), and never
       counted as missing.
  3. Enforces the Monday deadline: proceeds at or past the deadline with an explicit incomplete view;
     a late receipt arriving later revises the same cycle without re-firing already-started `action_id`s.
  4. Reconciles every finding's `action_id` against `starts.jsonl` (including crash recovery against git
     seed branches, dispatch queue, run records, and soundings), active ships, open PRs, prior rejections,
     and 90-day kill cooldowns. Provides `persist_action_start()` so `action_id` is written before any
     `pickup seed` or `soundings admit`.
  5. Invokes `sextant portfolio` when sextant is installed, or routes by rule alone when sextant is absent.
  6. Atomically writes `<log dir>/evolve-barrier-latest.json` (`cycle`, `deadline`, `expected`, `missing`,
     `plan_sha`, `north_star_revision`, `at`).
"""
import contextlib
import csv
import datetime as dt
import fcntl
import hashlib
import json
import math
import os
import posixpath
import re
import subprocess
import sys
import tempfile
from pathlib import Path

WAIT_WORDS = "the next step waits for a run to end"
HEX16_RE = re.compile(r"^[0-9a-f]{16}$")
CYCLE_RE = re.compile(r"^(\d{4})-W(\d{2})$")

RING0_PREFIXES = (
    ".claude/workflow.json",
    ".helloworld/",
    "modules/helloworld/",
    "modules/regatta/hooks/fence.py",
    "modules/regatta/hooks/agy_hook.py",
    "modules/regatta/bin/gate",
    "modules/regatta/bin/jev",
    "modules/keel/hooks/sheep_gate.py",
    "modules/lighthouse/hooks/secrets_guard.py",
    "modules/lighthouse/hooks/secrets_shell.py",
    "modules/lighthouse/hooks/secrets_out.py",
    "modules/lighthouse/hooks/secrets_door.py",
    "modules/lighthouse/hooks/secrets_policy.py",
    "modules/regatta/hooks/nolookup.py",
    "modules/regatta/hooks/run_context.py",
    "modules/lighthouse/hooks/account_guard.py",
    "modules/wharf/gate/",
    "modules/wharf/hooks/gh_policy.py",
    "modules/wharf/hooks/gh_reference.tsv",
    "modules/wharf/hooks/run_gh.py",
    "modules/wharf/hooks/owner_mark.py",
    "modules/wharf/bin/scopes",
    "modules/wharf/lib/scope_wall.py",
    "modules/wharf/bin/council",
    "modules/aurora/bin/scope-pass",
    "modules/aurora/lib/evolve_schema.py",
    "modules/plumb/bin/asks",
    "modules/plumb/bin/benefit",
    "modules/sextant/bin/sextant",
    "sextant/north-star.json",
    "reports/north-star.json",   # the same file in the vault, where the config dir's link may lead
    # The predicates that judge Ring 0 (sextant's portfoliolib keeps the same list: aurora routes by
    # rule alone without sextant, so neither imports the other).
    "modules/sextant/lib/portfoliolib.py",
    "modules/aurora/lib/reconcilelib.py",
)

# The loop's own branches, `…-evolve-<action_id>` (pickup seed evolve-<id>); see portfoliolib.
LOOP_BRANCH_RE = re.compile(r"(?:^|[/-])evolve-[0-9a-f]{16}(?:$|[^0-9a-z])")


def norm_path(p):
    """A leading `./` dropped, never a leading dot (`lstrip("./")` ate `.helloworld/`)."""
    p = str(p).strip()
    while p.startswith("./"):
        p = p[2:]
    return p


def path_hits(p, prefixes):
    """Does a finding's path reach one of `prefixes` (Ring 0, autofinish_exclude, autofinish_leaks)? A path that
    names the whole repo (empty or `.`), leaves it (a leading `/`, a `..` segment), sits under an entry, or names a
    folder holding one (`modules/`, `modules/regatta/hooks`) cannot be shown clear of it; compared case-folded, as
    a Mac's disk ignores case (S6's third landing, round 2). A `~`-led path or a glob cannot be shown clear either;
    `.` segments and doubled slashes are normalised away first (round 3). portfoliolib and reconcilelib keep one copy
    each, equal."""
    q = norm_path(p)
    if q in ("", ".") or q.startswith(("/", "~")) or ".." in q.split("/") or any(c in q for c in "*?["):
        return True
    q = posixpath.normpath(q)
    if q in ("", "."):
        return True
    q = q.casefold().rstrip("/")
    for r in prefixes:
        rl = str(r).casefold()
        rs = rl.rstrip("/")
        if not rs or q == rs or q.startswith(rl) or rs.startswith(q + "/"):
            return True
    return False


def _repo_resolves(common, cand):
    """True only when the target repo resolves to a directory (fails closed). The contract's
    `physical:` line and a candidate's `physical` key are not read: the field retired on 2026-11-07,
    as dispatch's `physical_ok` did (wharf-runs' CHANGELOG); dispatch's budget, scope and lock gates,
    pickup seed's workflow opt-in and checkpoint's live-write regexes (where a repo has them) still
    judge the build."""
    repo_val = cand.get("repo")
    if repo_val:
        rp = Path(str(repo_val)).expanduser()
        rp = rp if rp.is_absolute() else Path(common.PROJECTS) / rp
    elif cand.get("target_scope") and (Path(common.PROJECTS) / str(cand["target_scope"]) / ".git").exists():
        rp = Path(common.PROJECTS) / str(cand["target_scope"])  # as portfoliolib's _repo_policy resolves it
    else:
        return False
    return rp.is_dir()


class BarrierWaiting(Exception):
    """Raised before the cycle deadline when expected scope receipts are still missing."""
    def __init__(self, msg, payload):
        super().__init__(msg)
        self.payload = payload


@contextlib.contextmanager
def file_lock(target):
    p = Path(target)
    p.parent.mkdir(parents=True, exist_ok=True)
    lock_path = p.parent / (p.name + ".lock")
    fh = open(lock_path, "a+", encoding="utf-8")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        finally:
            fh.close()


def atomic_write_json(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix="." + p.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, p)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def parse_iso_utc(raw, label="timestamp"):
    s = str(raw).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    if len(s) == 10 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        s += "T00:00:00+00:00"
    try:
        val = dt.datetime.fromisoformat(s)
    except ValueError as e:
        raise ValueError("invalid %s %r (%s)" % (label, raw, e))
    if val.tzinfo is None:
        val = val.replace(tzinfo=dt.timezone.utc)
    return val.astimezone(dt.timezone.utc)


def iso_utc(val):
    return val.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cycle_of(val):
    iso = val.date().isocalendar()
    return "%04d-W%02d" % (iso[0], iso[1])


def cycle_monday(cycle):
    m = CYCLE_RE.match(str(cycle or ""))
    if not m:
        raise ValueError("invalid cycle %r (expected YYYY-Www)" % (cycle,))
    return dt.date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1)


def starts_ledger_path(state_dir):
    override = os.environ.get("EVOLVE_STARTS")
    return Path(override).expanduser() if override else (Path(state_dir) / "starts.jsonl")


def persist_action_start(state_dir, schema, action_id, kind, cycle, ref=None, at_iso=None):
    """Persist an action's start row under flock BEFORE `pickup seed` or `soundings admit`."""
    at_iso = at_iso or iso_utc(dt.datetime.now(dt.timezone.utc))
    row = {
        "action_id": str(action_id),
        "kind": str(kind),
        "at": str(at_iso),
        "cycle": str(cycle),
        "ref": str(ref) if ref is not None else None,
    }
    probs = schema.validate("start", row)
    if probs:
        raise ValueError("invalid start row: %s" % "; ".join(probs))
    p = starts_ledger_path(state_dir)
    with file_lock(p):
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
    return row


def soundings_paths(common):
    """(queue, starts ledger) as sextant's `soundings` resolves them, through its own path rule
    (SOUNDINGS_QUEUE / SOUNDINGS_STARTS, else the ideas pool): read only when an env variable named a
    file, an admitted sounding was never reconciled out (the landing review's pick B). (None, None)
    where sextant is absent or no pool is configured: then no sounding can have been admitted."""
    q = os.environ.get("SOUNDINGS_QUEUE")
    st = os.environ.get("SOUNDINGS_STARTS")
    if q or st:
        qp = Path(q).expanduser() if q else None
        sp = Path(st).expanduser() if st else (qp.parent / "soundings-starts.jsonl" if qp else None)
        return qp, sp
    tool = common.tool("soundings") if hasattr(common, "tool") else None
    if not tool:
        return None, None
    try:
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("_soundings_paths", str(tool))
        spec = importlib.util.spec_from_loader("_soundings_paths", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        return Path(mod.queue_path()), Path(mod.starts_path())
    except Exception:  # noqa: BLE001 - soundings' Stop (no pool) and any import failure alike
        return None, None


def load_starts_map(state_dir, schema, soundings_starts=None):
    """Read starts.jsonl and soundings' start ledger. Latest row per action_id wins."""
    paths = [starts_ledger_path(state_dir)]
    if soundings_starts:
        sp = Path(soundings_starts).expanduser()
        if sp not in paths:
            paths.append(sp)
    by_aid = {}
    for p in paths:
        if not p.exists():
            continue
        raw = p.read_text(encoding="utf-8")
        for idx, line in enumerate(raw.splitlines(), 1):
            if not line.strip():
                continue
            rec = json.loads(line)
            probs = schema.validate("start", rec)
            if probs:
                raise ValueError("%s:%d: %s" % (p.name, idx, "; ".join(probs)))
            aid = rec["action_id"]
            prev = by_aid.get(aid)
            # Keep non-null ref if an earlier or later row recorded it
            if prev and prev.get("ref") and not rec.get("ref"):
                merged = dict(rec)
                merged["ref"] = prev["ref"]
                by_aid[aid] = merged
            else:
                by_aid[aid] = rec
    return by_aid


def _anchor_path(common, reg, sname, sc):
    anc = sc.get("anchor")
    repos = reg.get("repos") if isinstance(reg.get("repos"), dict) else {}
    if isinstance(anc, str) and anc:
        if anc in repos and isinstance(repos[anc], dict) and repos[anc].get("path"):
            return Path(repos[anc]["path"]).expanduser()
        p = Path(anc).expanduser()
        return p if p.is_absolute() else (Path(common.PROJECTS) / p)
    if sname in repos and isinstance(repos[sname], dict) and repos[sname].get("path"):
        return Path(repos[sname]["path"]).expanduser()
    return Path(common.PROJECTS) / sname


def _quiet_manifest_verified(state_dir, sname, pub_name, expected_sha=None):
    # S5's manifest_sha is the hash of the opening run's manifest, `manifests/<label ':'→'-'>.opening.json`
    # (evolve's label_file(sc, ".opening")); the plain file is rewritten by later coverage runs.
    keys = list(dict.fromkeys([pub_name.replace(":", "-"), sname]))
    for key in keys:
        mp = Path(state_dir) / "manifests" / ("%s.opening.json" % key)
        if not mp.is_file():
            continue
        try:
            raw_bytes = mp.read_bytes()
            mdoc = json.loads(raw_bytes.decode("utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            return False
        if not isinstance(mdoc, dict) or mdoc.get("quiet_ok") is not True:
            return False
        if expected_sha:
            canon = hashlib.sha256(
                json.dumps(mdoc, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()
            raw_sha = hashlib.sha256(raw_bytes).hexdigest()
            if expected_sha not in (canon, raw_sha):
                return False
        return True
    return False


def _verify_confidential_scope(
    common, state_dir, schema, lens_classes, lens_ids, scope_pass_bin, sname, pub_name, cycle, pass_days
):
    """Verify confidential scope receipt via `scope-pass receipt`; PUB_NAME is the marker its stored files are under."""
    safe_pub = pub_name.replace(":", "-")
    # Check local pass receipt stub for not_due or quiet first
    # S5 writes every scope's receipt as `<state>/receipts/<label ':'→'-'>/<day>-receipt.json` (evolve's
    # _write_state_receipt); a confidential scope's label is its marker.
    for base in (Path(state_dir) / "receipts" / safe_pub,):
        for tag in list(pass_days):
            rp = base / ("%s-receipt.json" % tag)
            if rp.is_file():
                try:
                    rdoc = json.loads(rp.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    return "failed", []
                if isinstance(rdoc, dict) and rdoc.get("cycle") in (None, cycle):
                    rw = rdoc.get("receipt")
                    if rw == "not_due":
                        return "not_due", []
                    if rw == "quiet":
                        if _quiet_manifest_verified(state_dir, sname, pub_name, rdoc.get("manifest_sha")):
                            return "quiet", []
                        return "failed", []
                    if rw == "held":
                        return "held", []
                    if rw == "failed":
                        return "failed", []

    if not scope_pass_bin or not Path(scope_pass_bin).is_file():
        return "failed", []

    # scope-pass verifies only the day it is given: try each pass day (a Monday pass included)
    held = False
    certified = False
    for d in (list(pass_days) or [None]):
        cmd = [sys.executable, str(scope_pass_bin), "receipt", sname] + (["--day", d] if d else [])
        proc = subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        if proc.returncode == 0:
            certified = True
            break
        if proc.returncode == 3:
            held = True
    if not certified:
        return ("held", []) if held else ("failed", [])

    # Export receipt verified against vault upstream bytes! Read only checked neutral findings if exported.
    findings = []
    for ubase in (Path(state_dir) / "upstream" / safe_pub, Path(state_dir) / "upstream" / pub_name):
        found_any = False
        for tag in [cycle] + list(pass_days):
            fp = ubase / ("%s.findings.json" % tag)
            if not fp.is_file():
                continue
            try:
                fdoc = json.loads(fp.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return "failed", []
            probs = schema.validate("findings", fdoc, lens_classes)
            if probs or fdoc.get("cycle") != cycle:
                return "failed", []
            for f in fdoc.get("findings") or []:
                if lens_ids and f.get("lens") not in lens_ids:
                    return "failed", []
                f_clean = dict(f)
                f_clean["scope"] = pub_name
                if f_clean.get("target_scope") == sname:
                    f_clean["target_scope"] = pub_name
                    f_clean["action_id"] = schema.action_id(f_clean["id"], f_clean["action_version"], pub_name)
                f_clean["privacy_class"] = "confidential"
                findings.append(f_clean)
            found_any = True
            break
        if found_any:
            break
    return "complete", findings


def recorded_refs(ref, *mains):
    """Where a pass's records branch REF is read, in order: the local head, origin's, their archived refs once the
    records PR lands, then each primary branch in MAINS (origin's, then local). `evolve open`'s carry reads it too."""
    refs = ["refs/heads/%s" % ref, "refs/remotes/origin/%s" % ref, "refs/archive/%s" % ref, "refs/archive/origin/%s" % ref]
    for name in dict.fromkeys(mains):
        refs += ["refs/remotes/origin/%s" % name, "refs/heads/%s" % name]
    return refs


def _read_recorded_findings(homes, days, records_ref, primary_branch=None):
    """The findings a receipt certifies, where `evolve record` left them: on its records branch (`records_ref`,
    the local head, then origin's), since `_plumb_commit_repo` removes the working-tree copies once committed;
    the working tree only for `main` or no ref (S6's landing review, round 3). Once the records PR lands, GitHub
    deletes its head and sync.py archives the local copy (`refs/archive/…`, then `branch -D`), so the branch's
    archived refs and then the anchor's own primary branch are read next, committed blobs only (S6's third
    landing, round 1). The receipt itself is read on this host alone (`_verify_open_scope`), so a pass that ran
    on another yard still reads `missing` until S7 reads receipts across hosts (issue [evolve-s6])."""
    ref = records_ref if isinstance(records_ref, str) and records_ref.strip() else None
    if ref and ref != "main":
        for h in homes:
            mains = []
            try:
                m = primary_branch(h) if primary_branch else None
            except Exception:   # a peer's helper that fails reads as the default
                m = None
            for name in (m, "main"):
                if isinstance(name, str) and name and name not in mains:
                    mains.append(name)
            for d in days:
                for r in recorded_refs(ref, *mains):
                    try:
                        proc = subprocess.run(
                            ["git", "-C", str(h), "show", "%s:evolve/%s.findings.json" % (r, d)],
                            capture_output=True, text=True, timeout=30,
                            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
                    except (OSError, subprocess.SubprocessError):
                        continue
                    if proc.returncode == 0:
                        return proc.stdout
        return None
    for h in homes:
        for d in days:
            fp = h / "evolve" / ("%s.findings.json" % d)
            if fp.is_file():
                try:
                    return fp.read_text(encoding="utf-8")
                except OSError:
                    return None
    return None


def _verify_open_scope(common, reg, state_dir, schema, lens_classes, lens_ids, sname, sc, cycle, pass_days,
                       records_homes=None):
    """S5's receipt (`evolve record`, `evolve open --quiet-exit`): `<state>/receipts/<scope>/<day>-receipt.json`
    first, then `<records home>/evolve/<day>-receipt.json` (the vault for a vault-records scope, else its anchor);
    its findings at `<records home>/evolve/<day>.findings.json`."""
    if sc.get("not_due") is True:
        return "not_due", []
    anchor = _anchor_path(common, reg, sname, sc)
    homes = []
    for h in list(records_homes or []) + [anchor]:
        if h is not None and Path(h) not in homes:
            homes.append(Path(h))
    rec_candidates = []
    for d in pass_days:
        rec_candidates.append(Path(state_dir) / "receipts" / sname.replace(":", "-") / ("%s-receipt.json" % d))
        for h in homes:
            rec_candidates.append(h / "evolve" / ("%s-receipt.json" % d))

    rec_path = next((p for p in rec_candidates if p.is_file()), None)
    if rec_path is None:
        return "missing", []
    try:
        rdoc = json.loads(rec_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "failed", []
    if schema.validate("receipt", rdoc) or rdoc.get("cycle") != cycle or rdoc.get("scope") != sname:
        return "failed", []

    rword = rdoc["receipt"]
    if rword == "not_due":
        return "not_due", []
    if rword in ("held", "failed"):
        return rword, []
    if rword == "quiet":
        if _quiet_manifest_verified(state_dir, sname, sname, rdoc.get("manifest_sha")):
            return "quiet", []
        return "failed", []

    # complete: load and validate findings
    r_day = rdoc.get("day")
    days = list(dict.fromkeys(([r_day] if r_day else []) + list(pass_days)))
    ftext = _read_recorded_findings(homes, days, rdoc.get("records_ref"), getattr(common, "primary_branch", None))
    if ftext is None:
        return "failed", []
    try:
        fdoc = json.loads(ftext)
    except ValueError:
        return "failed", []
    if schema.validate("findings", fdoc, lens_classes) or fdoc.get("cycle") != cycle or fdoc.get("scope") != sname:
        return "failed", []

    out = []
    for f in fdoc.get("findings") or []:
        if lens_ids and f.get("lens") not in lens_ids:
            return "failed", []
        expected_aid = schema.action_id(f["id"], f["action_version"], f["target_scope"])
        if f.get("action_id") != expected_aid:
            return "failed", []
        out.append(dict(f))
    return "complete", out


def _discover_live_artifacts(common, reg, state_dir, soundings_queue=None):
    """Scan active git branches, dispatch queue, run records, open PRs, soundings, and rejections/cooldowns."""
    found_refs = {}       # action_id -> (reason, ref)
    open_auto_pr_repos = set()
    rejected_aids = set()
    cooldown_keys = {}    # ("finding:<id>" | "theme:<id>") -> expiry_date

    # Not built here (the landing review's pick B): active ships, the dispatch queue and open PRs are
    # read only from the EVOLVE_*_JSON files a test or a caller names. Their live reads (`dispatch-queue
    # list --json`, open PRs) are S7's, whose enact re-checks one open auto-PR per repo and the queue
    # before it starts anything; until S7 nothing starts from the plan. Soundings' queue and start
    # ledger are read by soundings' own path rule (soundings_paths).

    # 1. Active ships / branches override or git refs across non-confidential repos
    ships_env = os.environ.get("EVOLVE_ACTIVE_SHIPS_JSON")
    if ships_env and Path(ships_env).is_file():
        try:
            for s in json.loads(Path(ships_env).read_text(encoding="utf-8")):
                br = str(s.get("branch") or "") if isinstance(s, dict) else str(s)
                m = re.search(r"evolve-([0-9a-f]{16})\b", br)
                if m:
                    found_refs.setdefault(m.group(1), ("active_ship", br))
        except (OSError, ValueError):
            pass

    conf_scopes = common.confidential_scopes(reg=reg)
    repos = reg.get("repos") if isinstance(reg.get("repos"), dict) else {}
    conf_repo_keys = set()
    for cs_dict in conf_scopes.values():
        conf_repo_keys.update(common.scope_members(cs_dict, repos))
    for rname, rinfo in sorted(repos.items()):
        if not isinstance(rinfo, dict) or not rinfo.get("path"):
            continue
        if rname in conf_repo_keys:
            continue
        rp = Path(rinfo["path"]).expanduser()
        if not (rp / ".git").exists():
            continue
        proc = subprocess.run(
            ["git", "-C", str(rp), "for-each-ref", "--format=%(refname:short)", "refs/heads/claude/", "refs/remotes/origin/claude/"],
            capture_output=True, text=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        )
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                m = re.search(r"evolve-([0-9a-f]{16})\b", line)
                if m:
                    found_refs.setdefault(m.group(1), ("seed_or_branch", line.strip()))

    # 2. Dispatch queue entries
    q_env = os.environ.get("EVOLVE_QUEUE_JSON")
    if q_env and Path(q_env).is_file():
        try:
            qdoc = json.loads(Path(q_env).read_text(encoding="utf-8"))
            entries = qdoc.get("entries") if isinstance(qdoc, dict) else qdoc
            for e in entries or []:
                if isinstance(e, dict) and e.get("state") in (None, "queued", "running", "claimed"):
                    br = str(e.get("branch") or e.get("qid") or "")
                    m = re.search(r"evolve-([0-9a-f]{16})\b", br)
                    if m:
                        found_refs.setdefault(m.group(1), ("queued_dispatch", br))
        except (OSError, ValueError):
            pass

    # 3. Run records
    for rdir in (
        Path(os.environ.get("EVOLVE_RUN_RECORDS") or (Path(common.LOG_DIR) / "evolve" / "runs")),
        Path(os.environ.get("HARNESS_RUNS_DIR") or (Path(common.LOG_DIR) / "harness-runs")),
    ):
        if rdir.is_dir():
            for rf in sorted(rdir.glob("*.json")):
                try:
                    rec = json.loads(rf.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if not isinstance(rec, dict):
                    continue
                aid = rec.get("action_id")
                br = str(rec.get("branch") or rec.get("name") or "")
                if not aid:
                    m = re.search(r"evolve-([0-9a-f]{16})\b", br)
                    aid = m.group(1) if m else None
                if aid and HEX16_RE.match(str(aid)):
                    found_refs.setdefault(str(aid), ("run_record", str(rec.get("id") or br or rf.stem)))

    # 4. Open PRs
    prs_env = os.environ.get("EVOLVE_OPEN_PRS_JSON")
    if prs_env and Path(prs_env).is_file():
        try:
            for pr in json.loads(Path(prs_env).read_text(encoding="utf-8")):
                if not isinstance(pr, dict):
                    continue
                br = str(pr.get("branch") or pr.get("headRefName") or "")
                repo_n = str(pr.get("repo") or "").rsplit("/", 1)[-1]
                m = re.search(r"evolve-([0-9a-f]{16})\b", br)
                if m:
                    found_refs.setdefault(m.group(1), ("open_pr", "%s#%s" % (repo_n, pr.get("number", "?"))))
                    if repo_n:
                        open_auto_pr_repos.add(repo_n)
                elif pr.get("auto") and repo_n:
                    open_auto_pr_repos.add(repo_n)
        except (OSError, ValueError):
            pass

    # 5. Soundings queue, by soundings' own path rule
    sq = soundings_queue
    if sq and Path(sq).is_file():
        try:
            sdoc = json.loads(Path(sq).read_text(encoding="utf-8"))
            for e in (sdoc.get("entries") or []) if isinstance(sdoc, dict) else []:
                if isinstance(e, dict) and e.get("state") in ("queued", "scheduled", "launched"):
                    if e.get("action_id"):
                        found_refs.setdefault(str(e["action_id"]), ("queued_sounding", str(e.get("slug") or "")))
        except (OSError, ValueError):
            pass

    # 6. Prior rejections & 90-day kill cooldowns in <state_dir>/decisions.jsonl
    dec_file = Path(state_dir) / "decisions.jsonl"
    if dec_file.is_file():
        for line in dec_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            verdict = d.get("verdict") or d.get("route")
            if verdict in ("rejected", "declined") and d.get("action_id"):
                rejected_aids.add(str(d["action_id"]))
            if verdict == "kill":
                days = int(d.get("cooldown_days") or 90)
                ds = str(d.get("date") or d.get("at") or "")[:10]
                try:
                    exp = dt.date.fromisoformat(ds) + dt.timedelta(days=days)
                except ValueError:
                    continue
                if d.get("finding_id"):
                    cooldown_keys["finding:" + str(d["finding_id"])] = exp
                if d.get("theme_id"):
                    cooldown_keys["theme:" + str(d["theme_id"])] = exp

    return found_refs, open_auto_pr_repos, rejected_aids, cooldown_keys


# ---- Aurora Rule-Only Router (used when sextant is not installed) -------------------------------

def _rule_only_claude_spend(common, mon, sun):
    ratio, entry = common.cost_ratio("anthropic")
    if ratio is None or entry is None or ratio <= 0:
        return {"status": "unknown", "g6": "red", "reason": "no anthropic cost ratio"}
    ceil_list = 10.0 / ratio
    usage_root = Path(os.environ.get("USAGE_DATA") or common.LOG_DIR).expanduser()
    spent = 0.0
    # An unread meter is unknown and red, never $0 (the landing review).
    if not usage_root.is_dir():
        return {"status": "unknown", "g6": "red", "reason": "usage-report folder does not read"}
    cdirs = [c / "calls" for c in sorted(usage_root.iterdir()) if c.is_dir() and (c / "calls").is_dir()]
    if not cdirs:
        return {"status": "unknown", "g6": "red", "reason": "no host's calls/ folder in the usage-report folder"}
    day = mon
    while day <= sun:
        ds = day.isoformat()
        for cd in cdirs:
            cf = cd / ("%s.csv" % ds)
            if cf.is_file():
                try:
                    with open(cf, "r", encoding="utf-8", newline="") as fh:
                        for r in csv.DictReader(fh):
                            br = (r.get("branch") or "")
                            sk = (r.get("skill") or "").lstrip("/")
                            # usage-report's column is `cost`; the loop's branches are
                            # `…-evolve-<action_id>` (LOOP_BRANCH_RE), not any `-evolve-`.
                            if LOOP_BRANCH_RE.search(br) or sk in ("aurora", "sextant", "dream", "embark"):
                                spent += float(r.get("cost") or 0.0)
                except (OSError, ValueError, csv.Error):
                    return {"status": "unknown", "g6": "red", "reason": "unreadable usage-report CSV"}
        day += dt.timedelta(days=1)
    return {
        "status": "ok",
        "g6": "red" if spent > ceil_list else "green",
        "spent_list_usd": round(spent, 4),
        "held_list_usd": 0.0,
        "ceiling_list_usd": round(ceil_list, 4),
        "ceiling_effective_usd": 10.0,
        "ratio": ratio,
    }


def _paths_overlap(p1, p2):
    if not p1 or not p2:
        return True
    for a in p1:
        ac = str(a).strip().strip("/")
        if not ac:
            return True
        for b in p2:
            bc = str(b).strip().strip("/")
            if not bc or ac == bc or ac.startswith(bc + "/") or bc.startswith(ac + "/"):
                return True
    return False


def route_by_rule_alone(common, candidates_doc, cycle, now_dt):
    """Deterministic maintenance-only router when `sextant` is not installed."""
    mon = cycle_monday(cycle)
    sun = mon + dt.timedelta(days=6)
    now_str = iso_utc(now_dt)
    claude_m = _rule_only_claude_spend(common, mon, sun)
    providers = {
        "claude": claude_m,
        "codex": {"status": "unknown", "g6": "red", "reason": "sextant absent; rule-only mode"},
        "gemini": {"status": "unknown", "g6": "red", "reason": "sextant absent; rule-only mode"},
    }
    routes = {k: [] for k in ("build", "sound", "pin", "propose", "park", "kill")}
    items = []
    open_prs = set(candidates_doc.get("open_auto_pr_repos") or [])
    builds_count = 0
    builds_usd = 0.0
    used_paths = {}

    for cand in sorted(candidates_doc.get("candidates") or [], key=lambda c: (float(c.get("est_list_usd") or 0.0), str(c.get("id") or ""))):
        aid = cand["action_id"]
        fid = cand["id"]
        scope = cand["scope"]
        tscope = cand.get("target_scope") or scope
        title = str(cand.get("title") or cand.get("need") or fid)
        need = str(cand.get("need") or title)
        prov = str(cand.get("provider") or "claude").lower()
        oc = str(cand.get("outcome_class") or "").lower()
        lens = str(cand.get("lens") or "").lower()
        maint = oc in ("maintenance", "hygiene", "bug", "fix", "reliability", "safeguard", "security", "p0", "broken_check", "safety") \
            or lens in ("reliability", "hygiene", "security", "conformance", "maintenance")
        raw_paths = cand.get("paths")
        # a `paths` that is not a list of strings cannot be judged off Ring 0: read as touching it (portfoliolib's
        # paths_readable; S6's third landing, round 1)
        paths_ok = raw_paths is None or (isinstance(raw_paths, list) and all(isinstance(x, str) for x in raw_paths))
        paths = [norm_path(p) for p in (raw_paths or [])] if paths_ok else []
        ring0 = bool(cand.get("ring0")) or not paths_ok or any(
            path_hits(p, RING0_PREFIXES) for p in paths
        )

        def add_item(rt, why, lands=None, forecast=0.0, wake=None):
            rec = {
                "action_id": aid, "finding_id": fid, "merged_finding_ids": [fid], "merged_scopes": [scope],
                "scope": scope, "target_scope": tscope, "title": title, "need": need,
                "route": rt, "lands": lands, "provider": prov, "arm": rt,
                "forecast_list_usd": round(float(forecast), 4), "goal_ref": None, "goal_priority": None,
                "displaces": None, "control_slot": False, "wake_when": wake,
                "expiry": (mon + dt.timedelta(days=28)).isoformat() if rt == "park" else None,
                "cooldown_days": 90 if rt == "kill" else None, "reason": why,
            }
            routes[rt].append(rec)
            items.append(rec)

        if cand.get("proposed_route") == "kill" and not cand.get("live_venture_end"):
            add_item("kill", "kill criterion met (rule-only)")
            continue
        if not maint:
            add_item("park", "sextant not installed: strategic allocation blocked (rule-only)", wake="sextant_installed")
            continue
        if not cand.get("reversible") or ring0:
            add_item("propose", "irreversible or Ring-0 maintenance item (rule-only)")
            continue
        if not [p for p in paths if p.strip("/")]:
            # Ring 0 is judged on paths: none named cannot be ruled out (the landing review's pick A).
            add_item("propose", "names no paths, so Ring 0 cannot be ruled out (rule-only)")
            continue
        if not _repo_resolves(common, cand):
            add_item("park", "target repo does not resolve (rule-only)", wake="repo_resolves")
            continue
        forecast = float(cand.get("est_list_usd") or 15.0) or 15.0
        path_conflict = any(_paths_overlap(paths, prev_p) for prev_p in used_paths.get(tscope, []))
        if (
            cand.get("auto_constructible")
            and cand.get("acceptance_check")
            and prov == "claude"
            and claude_m["status"] == "ok"
            and (claude_m["spent_list_usd"] + builds_usd + forecast) <= claude_m["ceiling_list_usd"]
            and builds_count < 3
            and (builds_usd + forecast) <= 45.0
            and tscope not in open_prs
            and not path_conflict
        ):
            builds_count += 1
            builds_usd += forecast
            used_paths.setdefault(tscope, []).append(paths)
            add_item("build", "authorised maintenance build (rule-only)", lands="auto", forecast=forecast)
        else:
            add_item("park", f"deferred under rule-only caps — {WAIT_WORDS}", wake="rule_only_capacity")

    parked = list(routes["park"])
    for idx, comm in enumerate(routes["build"] + routes["propose"]):
        comm["displaces"] = ("%s: %s" % (parked[min(idx, len(parked) - 1)]["finding_id"], parked[min(idx, len(parked) - 1)]["title"])) if parked else "none"

    return {
        "version": 1,
        "cycle": cycle,
        "at": now_str,
        "mode": "rule_only",
        "north_star": {
            "revision": None,
            "strategic": False,
            "unusable": False,
            "why": "sextant is not installed; aurora routed by rule alone",
            "memo_line": "Sextant is not installed: aurora routed maintenance by rule alone; strategic allocation is blocked.",
            "caps": {"builds_per_week": 3, "builds_usd_list_per_week": 45, "soundings_per_week": 0, "control_slots_per_week": 0},
        },
        "providers": providers,
        "g6": "red",
        "framework_share": {"ratio": 0.0, "pct": 0.0, "framework_list_usd": 0.0, "fleet_list_usd": 0.0, "note": "rule-only"},
        "goal_tradeoffs": [],
        "merged": [],
        "control_slot": None,
        "decisions_cap": 5,
        "routes": routes,
        "items": items,
    }


# ---- Main Reconcile Orchestrator ----------------------------------------------------------------

def run_reconcile(
    common, schema, state_dir, load_lenses_fn, peer_fn, scope_pass_bin,
    cycle=None, day=None, cutoff=None, deadline=None, now_str=None,
    out_candidates=None, out_plan=None, out_barrier=None, force=False, records_homes_fn=None,
):
    reg, unreadable = common.read_registry()
    if unreadable:
        raise RuntimeError("registry unreadable")
    if not isinstance(reg, dict):
        reg = {"repos": {}, "scopes": {}}

    lenses_doc = load_lenses_fn()
    lens_classes = lenses_doc.get("outcome_classes")
    lens_ids = set(lenses_doc.get("_lens_ids") or [])

    now_dt = parse_iso_utc(now_str or os.environ.get("EVOLVE_NOW"), "now") if (now_str or os.environ.get("EVOLVE_NOW")) \
        else dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    now_iso = iso_utc(now_dt)
    cycle = cycle or cycle_of(now_dt)
    mon = cycle_monday(cycle)
    sun_before = mon - dt.timedelta(days=1)
    pass_days = [day] if day else [sun_before.isoformat(), mon.isoformat()]

    cutoff_iso = iso_utc(parse_iso_utc(cutoff, "cutoff")) if cutoff else ("%sT23:59:59Z" % pass_days[0])
    deadline_dt = parse_iso_utc(deadline, "deadline") if deadline else dt.datetime(
        mon.year, mon.month, mon.day, 2, 0, 0, tzinfo=dt.timezone.utc
    )
    deadline_iso = iso_utc(deadline_dt)

    # Resolve sextant binary (respecting EVOLVE_SEXTANT=none or missing peer)
    sex_env = os.environ.get("EVOLVE_SEXTANT")
    if sex_env == "none":
        sextant_bin = None
    elif sex_env:
        sextant_bin = Path(sex_env).expanduser()
    else:
        p = peer_fn("sextant")
        sextant_bin = Path(p) if p and Path(p).is_file() else None

    ns_rev = None
    if sextant_bin:
        chk = subprocess.run([sys.executable, str(sextant_bin), "north-star", "check", "--json"], capture_output=True, text=True)
        if chk.returncode in (0, 3, 4):
            try:
                ns_rev = json.loads(chk.stdout).get("revision")
            except ValueError:
                ns_rev = None

    scopes_map = reg.get("scopes") if isinstance(reg.get("scopes"), dict) else {}
    conf_scopes = common.confidential_scopes(reg=reg)

    expected = []
    statuses = {}
    by_state = {"complete": [], "quiet": [], "held": [], "failed": [], "not_due": [], "missing": []}
    raw_findings = []

    for sname in sorted(scopes_map):
        sc = scopes_map[sname] if isinstance(scopes_map[sname], dict) else {}
        is_conf = sname in conf_scopes
        marker = common.scope_marker(sname) if is_conf else sname
        expected.append(sname)
        if is_conf:
            st, f_list = _verify_confidential_scope(
                common, state_dir, schema, lens_classes, lens_ids, scope_pass_bin, sname, marker, cycle, pass_days
            )
        else:
            try:
                homes = records_homes_fn(sname, sc) if records_homes_fn else []
            except Exception:  # noqa: BLE001  a home it cannot work out is one fewer place to look
                homes = []
            st, f_list = _verify_open_scope(
                common, reg, state_dir, schema, lens_classes, lens_ids, sname, sc, cycle, pass_days,
                records_homes=homes,
            )
        statuses[sname] = st
        if st in ("complete", "quiet", "not_due"):
            by_state[st].append(sname)
        else:
            if st in by_state and st != "missing":
                by_state[st].append(sname)
            by_state["missing"].append(sname)
        raw_findings.extend(f_list)

    missing = list(by_state["missing"])
    if missing and now_dt < deadline_dt and not force:
        payload = {
            "status": "waiting_for_deadline",
            "cycle": cycle,
            "cutoff": cutoff_iso,
            "deadline": deadline_iso,
            "at": now_iso,
            "expected": expected,
            "missing": missing,
            "statuses": statuses,
            "reason": "waiting until %s for %d scope(s) — %s" % (deadline_iso, len(missing), WAIT_WORDS),
        }
        raise BarrierWaiting(payload["reason"], payload)

    # Reconcile findings by action_id against starts ledger, crash recovery, ships, PRs, rejections, cooldowns
    s_queue, s_starts = soundings_paths(common)
    starts_map = load_starts_map(state_dir, schema, s_starts)
    found_refs, open_auto_pr_repos, rejected_aids, cooldown_keys = _discover_live_artifacts(
        common, reg, state_dir, s_queue)

    reconciled_out = []
    already_started_in_cycle = []
    eligible = []
    seen_aids_this_pass = set()

    for f in raw_findings:
        aid = f["action_id"]
        if aid in seen_aids_this_pass:
            continue
        seen_aids_this_pass.add(aid)

        # Crash recovery: if aid was persisted in starts.jsonl with ref=None before a crash, reconcile ref now!
        srec = starts_map.get(aid)
        if srec is not None:
            if srec.get("ref") is None and aid in found_refs:
                _, disc_ref = found_refs[aid]
                srec = persist_action_start(state_dir, schema, aid, srec["kind"], srec["cycle"], ref=disc_ref, at_iso=now_iso)
                starts_map[aid] = srec
                reconciled_out.append({"action_id": aid, "finding_id": f["id"], "reason": "crash_reconciled_active", "ref": disc_ref})
                if srec.get("cycle") == cycle:
                    already_started_in_cycle.append(aid)
                continue
            if srec.get("ref") is not None or srec.get("cycle") != cycle:
                reconciled_out.append({"action_id": aid, "finding_id": f["id"], "reason": "already_started", "ref": srec.get("ref")})
                if srec.get("cycle") == cycle:
                    already_started_in_cycle.append(aid)
                continue
            # Same-cycle start row with ref=None and nothing in git/queue/runs/soundings: crash occurred before
            # pickup seed created anything, so after verifying seed/queue/run are clean, retry in this cycle is safe.
            f = dict(f)
            f["crash_retry_verified"] = True

        if aid in found_refs:
            why, ref = found_refs[aid]
            reconciled_out.append({"action_id": aid, "finding_id": f["id"], "reason": why, "ref": ref})
            continue

        if aid in rejected_aids:
            reconciled_out.append({"action_id": aid, "finding_id": f["id"], "reason": "prior_rejection", "ref": None})
            continue

        exp_f = cooldown_keys.get("finding:" + str(f["id"]))
        exp_t = cooldown_keys.get("theme:" + str(f.get("theme_id") or "")) if f.get("theme_id") else None
        active_exp = max([d for d in (exp_f, exp_t) if d is not None], default=None)
        if active_exp and now_dt.date() <= active_exp:
            reconciled_out.append({
                "action_id": aid, "finding_id": f["id"], "reason": "cooldown_90d", "ref": active_exp.isoformat()
            })
            continue

        eligible.append(f)

    cycle_dir = Path(state_dir) / "cycles" / cycle
    cand_path = Path(out_candidates).expanduser() if out_candidates else (cycle_dir / "candidates.json")
    plan_path = Path(out_plan).expanduser() if out_plan else (cycle_dir / "plan.json")
    barrier_path = Path(
        out_barrier or os.environ.get("EVOLVE_BARRIER_FILE") or (Path(common.LOG_DIR) / "evolve-barrier-latest.json")
    ).expanduser()

    candidates_doc = {
        "version": 1,
        "cycle": cycle,
        "cutoff": cutoff_iso,
        "deadline": deadline_iso,
        "at": now_iso,
        "north_star_revision": ns_rev,
        "incomplete_view": bool(missing),
        "scopes": {
            "expected": expected,
            "complete": by_state["complete"],
            "quiet": by_state["quiet"],
            "held": by_state["held"],
            "failed": by_state["failed"],
            "not_due": by_state["not_due"],
            "missing": missing,
        },
        "open_auto_pr_repos": sorted(open_auto_pr_repos),
        "already_started_in_cycle": sorted(set(already_started_in_cycle)),
        "reconciled_out": reconciled_out,
        "candidates": eligible,
    }
    atomic_write_json(cand_path, candidates_doc)

    if sextant_bin:
        pf = subprocess.run(
            [
                sys.executable, str(sextant_bin), "portfolio",
                "--candidates", str(cand_path),
                "--out", str(plan_path),
                "--cycle", cycle,
                "--now", now_iso,
                "--json",
            ],
            capture_output=True, text=True,
        )
        if pf.returncode != 0:
            raise RuntimeError("sextant portfolio failed (exit %d): %s" % (pf.returncode, (pf.stderr or pf.stdout).strip()))
        plan_doc = json.loads(plan_path.read_text(encoding="utf-8"))
        mode = "portfolio"
    else:
        plan_doc = route_by_rule_alone(common, candidates_doc, cycle, now_dt)
        atomic_write_json(plan_path, plan_doc)
        mode = "rule_only"

    plan_sha = hashlib.sha256(plan_path.read_bytes()).hexdigest()
    barrier_doc = {
        "version": 1,
        "cycle": cycle,
        "cutoff": cutoff_iso,
        "deadline": deadline_iso,
        "at": now_iso,
        "expected": expected,
        "missing": missing,
        "statuses": statuses,
        "incomplete_view": bool(missing),
        "north_star_revision": ns_rev,
        "plan_sha": plan_sha,
        "mode": mode,
    }
    atomic_write_json(barrier_path, barrier_doc)

    return {
        "barrier": barrier_doc,
        "barrier_file": str(barrier_path),
        "candidates_file": str(cand_path),
        "plan_file": str(plan_path),
        "candidates_count": len(eligible),
        "reconciled_count": len(reconciled_out),
        "routes": {k: len(v) for k, v in plan_doc.get("routes", {}).items()},
    }
