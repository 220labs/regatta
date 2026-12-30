"""Stateless portfolio selection and per-provider ceiling meter (Evolve S6; stdlib, Python 3.9).

Reads the North Star exclusively through S4's `sextant north-star` CLI (`check --json` and `show --json`),
never parsing `north-star.json` directly. Evaluates per-provider week-to-date loop spend (`claude`, `codex`,
`gemini`), writes `RESERVATION` rows in plumb's state dir, merges shared causes, enforces hard constraints
and route predicates, ranks within goals, records displacement and framework share, and routes one eligible
reversible build a week to `propose` as the counterfactual control slot.
"""
import contextlib
import csv
import datetime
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

PROVIDERS = (
    ("claude", 10.0, "effective", "anthropic"),
    ("codex", 150.0, "list", "codex"),
    ("gemini", 350.0, "list", "agy-gemini"),
)

DEFAULT_CAPS = {
    "builds_per_week": 3,
    "builds_usd_list_per_week": 45.0,
    "soundings_per_week": 2,
    "control_slots_per_week": 1,
}

DEFAULT_BUILD_FORECAST_USD = 15.0
DEFAULT_SOUND_FORECAST_USD = 12.0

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
    # The predicates that judge Ring 0 are Ring 0 themselves (the loop doc's Ring 0). aurora's
    # reconcilelib keeps its own copy of this list: aurora routes by rule alone without sextant.
    "modules/sextant/lib/portfoliolib.py",
    "modules/aurora/lib/reconcilelib.py",
)


def paths_readable(cand):
    """True when a finding's `paths` is absent or a list of strings. Any other shape (a bare string, whose
    characters a loop would judge one by one, a list of objects) cannot be judged against Ring 0 or
    autofinish_exclude: the checks read it as touching both, and it never merges (S6's third landing, round 1)."""
    v = cand.get("paths")
    return v is None or (isinstance(v, list) and all(isinstance(x, str) for x in v))


def norm_path(p):
    """A repo-relative path as the prefixes spell it: a leading `./` dropped, never a leading dot
    (`str.lstrip("./")` turned `.helloworld/x` into `helloworld/x`, the landing review)."""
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


# The loop's own branches: `pickup seed evolve-<action_id>` makes `…-evolve-<16 hex>`. A bare
# `-evolve-` matched the loop's own build branches (evolve-s6-portfolio), whose spend is not the
# loop's (the landing review).
LOOP_BRANCH_RE = re.compile(r"(?:^|[/-])evolve-[0-9a-f]{16}(?:$|[^0-9a-z])")

# The routes that start an action this cycle: their reservations and ask credits are kept.
STARTING_ROUTES = ("build", "sound", "pin")

MAINTENANCE_CLASSES = frozenset({
    "maintenance", "hygiene", "bug", "fix", "reliability", "safeguard", "security", "p0", "broken_check", "safety"
})


class PortfolioError(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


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


def parse_now(now_str=None):
    raw = now_str or os.environ.get("PORTFOLIO_NOW")
    if not raw:
        return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    s = str(raw).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    if len(s) == 10 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        s += "T00:00:00+00:00"
    try:
        dt_val = datetime.datetime.fromisoformat(s)
    except ValueError as e:
        raise PortfolioError(f"invalid --now timestamp {raw!r}: {e}", code=2)
    if dt_val.tzinfo is None:
        dt_val = dt_val.replace(tzinfo=datetime.timezone.utc)
    return dt_val.astimezone(datetime.timezone.utc)


def iso_utc(dt_val):
    return dt_val.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cycle_of(dt_val):
    iso = dt_val.date().isocalendar()
    return f"{iso[0]:04d}-W{iso[1]:02d}"


def cycle_bounds(cycle):
    m = CYCLE_RE.match(str(cycle or ""))
    if not m:
        raise PortfolioError(f"invalid cycle {cycle!r} (expected YYYY-Www)", code=2)
    yr, wk = int(m.group(1)), int(m.group(2))
    try:
        mon = datetime.date.fromisocalendar(yr, wk, 1)
    except ValueError as e:
        raise PortfolioError(f"invalid cycle {cycle!r}: {e}", code=2)
    sun = mon + datetime.timedelta(days=6)
    return mon, sun


def read_north_star_via_verb(sextant_bin):
    """Read North Star strictly through S4's `sextant north-star` subcommands."""
    chk = subprocess.run(
        [sys.executable, str(sextant_bin), "north-star", "check", "--json"],
        capture_output=True, text=True
    )
    if chk.returncode not in (0, 3, 4):
        raise PortfolioError(
            f"sextant north-star check failed (exit {chk.returncode}): {(chk.stderr or chk.stdout).strip()}",
            code=2,
        )
    try:
        chk_data = json.loads(chk.stdout)
    except ValueError as e:
        raise PortfolioError(f"sextant north-star check returned non-JSON: {e}", code=2)

    strategic = bool(chk_data.get("strategic"))
    unusable = chk.returncode == 4
    why = chk_data.get("why") or ""
    rev = chk_data.get("revision")

    doc = None
    if not unusable:
        shw = subprocess.run(
            [sys.executable, str(sextant_bin), "north-star", "show", "--json"],
            capture_output=True, text=True
        )
        if shw.returncode == 0:
            try:
                doc = json.loads(shw.stdout).get("north_star")
            except ValueError as e:
                raise PortfolioError(f"sextant north-star show returned non-JSON: {e}", code=2)
        elif shw.returncode != 3:
            unusable = True
            strategic = False
            why = (shw.stderr or shw.stdout).strip() or "North Star unreadable"

    memo = None
    if not strategic:
        memo = f"No usable North Star ({why}): already-authorised maintenance runs, strategic allocation is blocked."

    caps = dict(DEFAULT_CAPS)
    if isinstance(doc, dict) and isinstance(doc.get("caps"), dict):
        for k in DEFAULT_CAPS:
            if k in doc["caps"] and isinstance(doc["caps"][k], (int, float)) and not isinstance(doc["caps"][k], bool):
                caps[k] = doc["caps"][k]

    weekly_ceilings = {
        p: {"usd": usd, "unit": unit, "ratio_key": rkey}
        for p, usd, unit, rkey in PROVIDERS
    }
    if isinstance(doc, dict) and isinstance(doc.get("ceilings"), dict):
        w = doc["ceilings"].get("weekly")
        if isinstance(w, dict):
            for p in weekly_ceilings:
                if isinstance(w.get(p), dict):
                    weekly_ceilings[p] = dict(w[p])

    goals = {}
    if isinstance(doc, dict) and isinstance(doc.get("goals"), list):
        for g in doc["goals"]:
            if isinstance(g, dict) and g.get("id") and all(
                g.get(k) not in (None, "", [], {}) and not isinstance(g.get(k), bool)
                for k in ("id", "outcome", "measure", "horizon", "priority")
            ) and isinstance(g.get("priority"), (int, float)) and not isinstance(g.get("priority"), bool):
                goals[str(g["id"])] = g

    return {
        "strategic": strategic,
        "unusable": unusable,
        "revision": rev,
        "why": why,
        "memo_line": memo,
        "caps": caps,
        "weekly_ceilings": weekly_ceilings,
        "goals": goals,
        "non_goals": (doc.get("non_goals") or []) if isinstance(doc, dict) else [],
        "error_budgets": (doc.get("error_budgets") or {}) if isinstance(doc, dict) else {},
        "confidential_reservation": doc.get("confidential_reservation") if isinstance(doc, dict) else None,
        "doc": doc,
    }


# ---- Spend Meter & Reservations -----------------------------------------------------------------

def plumb_evolve_dir(common):
    base = Path(os.environ.get("PLUMB_STATE") or (common.LOG_DIR / "plumb")).expanduser()
    return base / "evolve"


def reservations_path(common):
    override = os.environ.get("EVOLVE_RESERVATIONS")
    return Path(override).expanduser() if override else plumb_evolve_dir(common) / "reservations.jsonl"


def load_reservations(common):
    """Return (by_key_dict, error_or_None). Latest row per (action_id, cycle) wins so ledger stays append-only."""
    p = reservations_path(common)
    try:
        raw = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, None
    except OSError as e:
        return None, f"{p} is unreadable ({e})"
    by_key = {}
    for idx, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError as e:
            return None, f"{p}:{idx} is torn JSON ({e})"
        if not isinstance(r, dict) or not HEX16_RE.match(str(r.get("action_id") or "")) \
                or not CYCLE_RE.match(str(r.get("cycle") or "")) \
                or r.get("state") not in ("held", "reconciled", "released"):
            return None, f"{p}:{idx} has invalid reservation shape"
        by_key[(r["action_id"], r["cycle"])] = r
    return by_key, None


def append_reservations(common, rows):
    if not rows:
        return
    p = reservations_path(common)
    with file_lock(p):
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())


def _is_loop_claude_row(row):
    branch = (row.get("branch") or "").strip()
    skill = (row.get("skill") or "").strip().lstrip("/")
    entry = (row.get("entry") or "").strip()
    title = (row.get("title") or "").strip()
    if branch and (LOOP_BRANCH_RE.search(branch)
                   or branch.endswith("-embark") or "-embark-" in branch):
        return True
    if skill in ("aurora", "sextant", "dream", "embark", "evolve"):
        return True
    for txt in (entry, title):
        if txt.startswith("weekly-run:") or txt.startswith("evolve ") or txt.startswith("evolve:"):
            return True
    return False


def _framework_names(common):
    names = {"regatta"}
    ov = common.overlay_root() if hasattr(common, "overlay_root") else None
    if ov:
        names.add(Path(ov).name)
    layer = common.config_lines("atlas/layer") if hasattr(common, "config_lines") else []   # its first line, the repo's name
    if layer:
        names.add(layer[0])
    return names


def _is_framework_row(row, fw_names):
    if _is_loop_claude_row(row):
        return True
    repo = (row.get("project") or row.get("repo") or "").strip().rstrip("/")
    base = repo.rsplit("/", 1)[-1] if repo else ""
    return base in fw_names


def _extract_action_id_from_branch(branch):
    m = re.search(r"evolve-([0-9a-f]{16})\b", branch or "")
    return m.group(1) if m else None


def read_claude_week(common, mon, sun):
    """Return dict with status ('ok'|'unknown'), spent_list_usd, fleet_list_usd, framework_list_usd, by_action."""
    usage_root = Path(os.environ.get("USAGE_DATA") or common.LOG_DIR).expanduser()
    runs_dir = Path(os.environ.get("EVOLVE_RUN_RECORDS") or (common.LOG_DIR / "evolve" / "runs")).expanduser()

    # Cross-host check: any host named in this week's loop run records must have pushed usage-report CSVs
    expected_hosts = {}
    if runs_dir.exists():
        if not runs_dir.is_dir():
            return {"status": "unknown", "reason": f"{runs_dir} is not a directory"}
        for rf in sorted(runs_dir.glob("*.json")):
            try:
                rec = json.loads(rf.read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                return {"status": "unknown", "reason": f"unreadable loop run record {rf.name}: {e}"}
            if not isinstance(rec, dict):
                return {"status": "unknown", "reason": f"malformed loop run record {rf.name}"}
            prov = rec.get("provider") or "claude"
            if prov != "claude":
                continue
            ds = str(rec.get("date") or rec.get("started_at") or rec.get("at") or "")[:10]
            if not ds:
                continue
            try:
                d = datetime.date.fromisoformat(ds)
            except ValueError:
                return {"status": "unknown", "reason": f"bad date in loop run record {rf.name}"}
            if mon <= d <= sun:
                h = str(rec.get("host") or "").strip()
                if h and (h not in expected_hosts or d > expected_hosts[h]):
                    expected_hosts[h] = d

    host_call_dirs = {}
    if not usage_root.is_dir():
        return {"status": "unknown", "reason": f"usage-report folder {usage_root} does not read"}
    for child in sorted(usage_root.iterdir()):
        if child.is_dir() and (child / "calls").is_dir():
            host_call_dirs[child.name] = child / "calls"
    if (usage_root / "calls").is_dir() and not host_call_dirs:
        host_call_dirs["_local"] = usage_root / "calls"
    if not host_call_dirs:
        # An unread meter is unknown and red, never $0 (the design; the landing review).
        return {"status": "unknown", "reason": f"no host's calls/ folder under {usage_root}"}

    for h, latest_day in sorted(expected_hosts.items()):
        cdir = host_call_dirs.get(h)
        if cdir is None:
            return {
                "status": "unknown",
                "reason": f"host {h} ran loop work on {latest_day.isoformat()} and has not reported usage-report",
            }
        has_fresh = False
        for cf in cdir.glob("*.csv"):
            stem = cf.stem
            try:
                cd = datetime.date.fromisoformat(stem)
            except ValueError:
                continue
            if cd >= latest_day:
                has_fresh = True
                break
        if not has_fresh:
            return {
                "status": "unknown",
                "reason": f"host {h} ran loop work on {latest_day.isoformat()} and has no usage-report CSV since then",
            }

    loop_usd = 0.0
    fleet_usd = 0.0
    framework_usd = 0.0
    by_action = {}
    fw_names = _framework_names(common)

    day = mon
    days = []
    while day <= sun:
        days.append(day.isoformat())
        day += datetime.timedelta(days=1)

    for _, cdir in sorted(host_call_dirs.items()):
        for ds in days:
            cf = cdir / f"{ds}.csv"
            if not cf.exists():
                continue
            try:
                with open(cf, "r", encoding="utf-8", newline="") as fh:
                    reader = csv.DictReader(fh)
                    # usage-report's FIELDS name the list cost `cost` (plumb's bin/usage-report).
                    if not reader.fieldnames or "cost" not in reader.fieldnames:
                        return {"status": "unknown", "reason": f"{cf} has no cost header"}
                    for row in reader:
                        if None in row or row.get("cost") is None:
                            return {"status": "unknown", "reason": f"{cf} has a torn CSV row"}
                        try:
                            c = float(row["cost"] or 0.0)
                        except ValueError:
                            return {"status": "unknown", "reason": f"{cf} has non-numeric cost"}
                        if not math.isfinite(c) or c < 0:
                            return {"status": "unknown", "reason": f"{cf} has invalid cost {c}"}
                        fleet_usd += c
                        if _is_framework_row(row, fw_names):
                            framework_usd += c
                        if _is_loop_claude_row(row):
                            loop_usd += c
                            aid = _extract_action_id_from_branch(row.get("branch") or "")
                            if aid:
                                by_action[aid] = by_action.get(aid, 0.0) + c
            except (OSError, UnicodeDecodeError, csv.Error) as e:
                return {"status": "unknown", "reason": f"{cf} unreadable ({e})"}

    return {
        "status": "ok",
        "spent_list_usd": round(loop_usd, 6),
        "fleet_list_usd": round(fleet_usd, 6),
        "framework_list_usd": round(framework_usd, 6),
        "by_action": by_action,
    }


def load_rates_table(common):
    """Load S13's dated rate table. Before S13 lands, absence returns (None, 'no rate table ...')."""
    p = Path(os.environ.get("EVOLVE_RATES") or (plumb_evolve_dir(common) / "rates.json")).expanduser()
    if not p.is_file():
        return None, f"no rate table at {p} (S13 has not landed)"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None, f"rate table {p} unreadable ({e})"
    if not isinstance(data, dict) or not isinstance(data.get("models"), dict) or not data["models"]:
        return None, f"rate table {p} missing `models` map"
    for mname, rows in data["models"].items():
        if not isinstance(rows, list) or not rows:
            return None, f"rate table {p}: model {mname!r} has no dated rows"
        for r in rows:
            if not isinstance(r, dict) or not r.get("since") or not r.get("source"):
                return None, f"rate table {p}: model {mname!r} row missing `since` or `source`"
            for k in ("input_mtok", "cached_input_mtok", "output_mtok"):
                val = r.get(k)
                if not isinstance(val, (int, float)) or isinstance(val, bool) or not math.isfinite(val) or val < 0:
                    return None, f"rate table {p}: model {mname!r} invalid {k}"
    return data, None


def price_tokens(rates_doc, provider, model, day_str, input_tok, cached_tok, output_tok, cached_inside_input):
    """Return (list_usd, err_or_None) for one record on day_str."""
    defaults = rates_doc.get("defaults") if isinstance(rates_doc.get("defaults"), dict) else {}
    default_model = defaults.get(provider) or ("gpt-6-astra" if provider == "codex" else "gemini-4-neon")   # Antigravity's own default
    mkey = model or default_model
    rows = rates_doc["models"].get(mkey)
    if not rows:
        return None, f"model {mkey!r} not in rates.json"
    matched = None
    for r in rows:
        since = str(r["since"])[:10]
        until = str(r["until"])[:10] if r.get("until") else None
        if day_str >= since and (until is None or day_str <= until):
            matched = r
            break
    if matched is None:
        return None, f"no rate row for {mkey!r} covering {day_str}"
    in_tok = max(0, int(input_tok or 0))
    ca_tok = max(0, int(cached_tok or 0))
    ou_tok = max(0, int(output_tok or 0))
    uncached = max(0, in_tok - ca_tok) if cached_inside_input else in_tok
    usd = (
        uncached * float(matched["input_mtok"])
        + ca_tok * float(matched["cached_input_mtok"])
        + ou_tok * float(matched["output_mtok"])
    ) / 1_000_000.0
    return usd, None


def _read_gate_tokens_for(common, rates_doc, provider, mon, sun):
    """Read S9's per-call gate token log if present. Missing file -> (0.0, set(), None)."""
    p = Path(os.environ.get("EVOLVE_GATE_LOG") or (plumb_evolve_dir(common) / "gate-tokens.jsonl")).expanduser()
    if not p.exists():
        return 0.0, set(), {}, None
    try:
        raw = p.read_text(encoding="utf-8")
    except OSError as e:
        return None, set(), {}, f"{p} unreadable ({e})"
    total = 0.0
    seen_ids = set()
    by_action = {}
    prov_aliases = {"gemini": ("gemini", "antigravity", "agy"), "codex": ("codex", "openai")}.get(provider, (provider,))
    for idx, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError as e:
            return None, set(), {}, f"{p}:{idx} torn JSON ({e})"
        if not isinstance(r, dict):
            return None, set(), {}, f"{p}:{idx} not an object"
        if r.get("provider") not in prov_aliases:
            continue
        ds = str(r.get("date") or r.get("at") or "")[:10]
        try:
            d = datetime.date.fromisoformat(ds)
        except ValueError:
            return None, set(), {}, f"{p}:{idx} invalid date {ds!r}"
        if not (mon <= d <= sun):
            continue
        cached_inside = bool(r.get("cached_inside_input", provider == "codex"))
        usd, err = price_tokens(
            rates_doc, provider, r.get("model"), ds,
            r.get("input_tokens", 0), r.get("cached_input_tokens", 0), r.get("output_tokens", 0),
            cached_inside_input=cached_inside,
        )
        if err:
            return None, set(), {}, err
        total += usd
        if r.get("run_id"):
            seen_ids.add(str(r["run_id"]))
        aid = r.get("action_id") or _extract_action_id_from_branch(r.get("branch") or "")
        if aid and HEX16_RE.match(str(aid)):
            by_action[aid] = by_action.get(aid, 0.0) + usd
    return total, seen_ids, by_action, None


def read_codex_week(common, rates_doc, mon, sun):
    gate_usd, seen_runs, by_action, err = _read_gate_tokens_for(common, rates_doc, "codex", mon, sun)
    if err:
        return {"status": "unknown", "reason": err}
    runs_dir = Path(os.environ.get("HARNESS_RUNS_DIR") or (common.LOG_DIR / "harness-runs")).expanduser()
    if not runs_dir.exists():
        return {"status": "ok", "spent_list_usd": round(gate_usd, 6), "by_action": by_action}
    if not runs_dir.is_dir():
        return {"status": "unknown", "reason": f"{runs_dir} is not a directory"}
    total = gate_usd
    for rf in sorted(runs_dir.glob("codex-*.json")):
        try:
            rec = json.loads(rf.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            return {"status": "unknown", "reason": f"harness record {rf.name} unreadable ({e})"}
        if not isinstance(rec, dict):
            return {"status": "unknown", "reason": f"harness record {rf.name} is not an object"}
        rid = str(rec.get("id") or rf.stem)
        if rid in seen_runs:
            continue
        name = str(rec.get("name") or "")
        branch = str(rec.get("branch") or "")
        if not (
            LOOP_BRANCH_RE.search(name) or LOOP_BRANCH_RE.search(branch) or rec.get("loop") is True
            # the meta rotation's turns (Evolve S13): a packet repo's own branch has no action id, and a build of a
            # branch named after the rotation is not one
            or (name.startswith("evolve-meta-") and re.fullmatch(r"claude/evolve-meta-\d{4}-\d{2}-\d{2}", branch))
        ):
            continue
        ds = str(rec.get("started_at") or rec.get("finished_at") or rec.get("date") or "")[:10]
        began = rec.get("started")   # harness's own records carry the start as epoch seconds alone
        if not ds and isinstance(began, (int, float)) and not isinstance(began, bool) and began > 0:
            ds = datetime.date.fromtimestamp(began).isoformat()
        if not ds:
            return {"status": "unknown", "reason": f"harness record {rf.name} has no started_at date"}
        try:
            d = datetime.date.fromisoformat(ds)
        except ValueError:
            return {"status": "unknown", "reason": f"harness record {rf.name} bad date {ds!r}"}
        if not (mon <= d <= sun):
            continue
        cost = rec.get("cost") if isinstance(rec.get("cost"), dict) else rec.get("usage")
        if not isinstance(cost, dict):
            return {"status": "unknown", "reason": f"harness record {rf.name} has no token cost object"}
        for tk in ("input_tokens", "cached_input_tokens", "output_tokens"):
            tv = cost.get(tk, 0)
            if not isinstance(tv, int) or isinstance(tv, bool) or tv < 0:
                return {"status": "unknown", "reason": f"harness record {rf.name} invalid {tk}"}
        usd, perr = price_tokens(
            rates_doc, "codex", rec.get("model"), ds,
            cost.get("input_tokens", 0), cost.get("cached_input_tokens", 0), cost.get("output_tokens", 0),
            cached_inside_input=True,
        )
        if perr:
            return {"status": "unknown", "reason": perr}
        total += usd
        aid = rec.get("action_id") or _extract_action_id_from_branch(branch or name)
        if aid and HEX16_RE.match(str(aid)):
            by_action[aid] = by_action.get(aid, 0.0) + usd
    return {"status": "ok", "spent_list_usd": round(total, 6), "by_action": by_action}


def read_gemini_week(common, rates_doc, mon, sun):
    gate_usd, seen_runs, by_action, err = _read_gate_tokens_for(common, rates_doc, "gemini", mon, sun)
    if err:
        return {"status": "unknown", "reason": err}
    agy_log = Path(os.environ.get("EVOLVE_AGY_LOG") or (plumb_evolve_dir(common) / "agy-usage.jsonl")).expanduser()
    if not agy_log.exists():
        return {"status": "ok", "spent_list_usd": round(gate_usd, 6), "by_action": by_action}
    try:
        raw = agy_log.read_text(encoding="utf-8")
    except OSError as e:
        return {"status": "unknown", "reason": f"{agy_log} unreadable ({e})"}
    total = gate_usd
    for idx, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except ValueError as e:
            return {"status": "unknown", "reason": f"{agy_log}:{idx} torn JSON ({e})"}
        if not isinstance(rec, dict):
            return {"status": "unknown", "reason": f"{agy_log}:{idx} is not an object"}
        rid = str(rec.get("id") or rec.get("call_id") or "")
        if rid and rid in seen_runs:
            continue
        ds = str(rec.get("date") or rec.get("at") or rec.get("started_at") or "")[:10]
        if not ds:
            return {"status": "unknown", "reason": f"{agy_log}:{idx} missing date"}
        try:
            d = datetime.date.fromisoformat(ds)
        except ValueError:
            return {"status": "unknown", "reason": f"{agy_log}:{idx} bad date {ds!r}"}
        if not (mon <= d <= sun):
            continue
        usage = rec.get("usage") if isinstance(rec.get("usage"), dict) else rec
        in_tok = usage.get("input_tokens", usage.get("uncached_input_tokens", usage.get("prompt_tokens")))
        ca_tok = usage.get("cached_input_tokens", usage.get("cache_read_tokens", usage.get("cached_tokens", 0)))
        ou_tok = usage.get("output_tokens", usage.get("candidates_tokens"))
        if not isinstance(in_tok, int) or isinstance(in_tok, bool) or in_tok < 0 \
                or not isinstance(ca_tok, int) or isinstance(ca_tok, bool) or ca_tok < 0 \
                or not isinstance(ou_tok, int) or isinstance(ou_tok, bool) or ou_tok < 0:
            return {"status": "unknown", "reason": f"{agy_log}:{idx} invalid token counts"}
        usd, perr = price_tokens(
            rates_doc, "gemini", rec.get("model"), ds,
            in_tok, ca_tok, ou_tok,
            cached_inside_input=bool(rec.get("cached_inside_input", False)),
        )
        if perr:
            return {"status": "unknown", "reason": perr}
        total += usd
        aid = rec.get("action_id") or _extract_action_id_from_branch(str(rec.get("branch") or ""))
        if aid and HEX16_RE.match(str(aid)):
            by_action[aid] = by_action.get(aid, 0.0) + usd
    return {"status": "ok", "spent_list_usd": round(total, 6), "by_action": by_action}


def evaluate_providers(common, ns_info, cycle, now_str, replanned=frozenset(), record=True):
    """Evaluate all three provider meters, reconcile finished reservations, and return meter map.

    `replanned`: the action_ids this pass plans again. Their own held rows of this cycle are left
    out of `held`, since the pass forecasts them anew (a same-cycle re-run counted both; the landing
    review), and the pass releases the ones it no longer builds or sounds."""
    mon, sun = cycle_bounds(cycle)
    res_map, res_err = load_reservations(common)

    claude_raw = read_claude_week(common, mon, sun)
    rates_doc, rates_err = load_rates_table(common)
    if rates_err:
        codex_raw = {"status": "unknown", "reason": rates_err, "by_action": {}}
        gemini_raw = {"status": "unknown", "reason": rates_err, "by_action": {}}
    else:
        codex_raw = read_codex_week(common, rates_doc, mon, sun)
        gemini_raw = read_gemini_week(common, rates_doc, mon, sun)

    raw_by_prov = {"claude": claude_raw, "codex": codex_raw, "gemini": gemini_raw}

    # Reconcile held reservations whose action_id now appears in actual token logs
    reconcile_rows = []
    if res_err is None and res_map:
        for (aid, cyc), r in sorted(res_map.items()):
            if r.get("state") != "held":
                continue
            prov = r.get("provider")
            by_act = (raw_by_prov.get(prov) or {}).get("by_action") or {}
            if aid in by_act:
                updated = dict(r)
                updated["actual_usd"] = round(float(by_act[aid]), 4)
                updated["state"] = "reconciled"
                updated["at"] = now_str
                res_map[(aid, cyc)] = updated
                reconcile_rows.append(updated)
        if reconcile_rows and record:   # record=False: a read alone (aurora's `evolve meta`), the ledger as it was
            append_reservations(common, reconcile_rows)

    held_by_prov = {"claude": 0.0, "codex": 0.0, "gemini": 0.0}
    if res_err is None and res_map:
        for (_, cyc), r in res_map.items():
            if cyc == cycle and r.get("state") == "held" and r.get("provider") in held_by_prov \
                    and r.get("action_id") not in replanned:
                held_by_prov[r["provider"]] += float(r.get("forecast_usd") or 0.0)

    providers = {}
    for prov, def_usd, def_unit, def_rkey in PROVIDERS:
        c_cfg = ns_info["weekly_ceilings"].get(prov) or {"usd": def_usd, "unit": def_unit, "ratio_key": def_rkey}
        rkey = c_cfg.get("ratio_key") or def_rkey
        ratio, entry = common.cost_ratio(rkey)
        usd_val = float(c_cfg.get("usd", def_usd))
        unit = c_cfg.get("unit", def_unit)

        if ns_info["unusable"]:
            providers[prov] = {
                "status": "unknown", "g6": "red",
                "reason": f"North Star unusable ({ns_info['why']})",
                "spent_list_usd": None, "held_list_usd": None,
                "ceiling_list_usd": None, "ceiling_effective_usd": None, "ratio": None,
            }
            continue
        if res_err:
            providers[prov] = {
                "status": "unknown", "g6": "red", "reason": res_err,
                "spent_list_usd": None, "held_list_usd": None,
                "ceiling_list_usd": None, "ceiling_effective_usd": None, "ratio": None,
            }
            continue
        if ratio is None or entry is None or ratio <= 0 or not math.isfinite(ratio):
            providers[prov] = {
                "status": "unknown", "g6": "red",
                "reason": f"no usable cost ratio {rkey!r} in cost-ratio.json",
                "spent_list_usd": None, "held_list_usd": None,
                "ceiling_list_usd": None, "ceiling_effective_usd": None, "ratio": None,
            }
            continue

        ceil_list = usd_val if unit == "list" else (usd_val / ratio)
        ceil_eff = (usd_val * ratio) if unit == "list" else usd_val

        raw = raw_by_prov[prov]
        if raw.get("status") != "ok":
            providers[prov] = {
                "status": "unknown", "g6": "red",
                "reason": raw.get("reason") or f"{prov} week spend unreadable",
                "spent_list_usd": None, "held_list_usd": round(held_by_prov[prov], 4),
                "ceiling_list_usd": round(ceil_list, 4),
                "ceiling_effective_usd": round(ceil_eff, 4),
                "ratio": ratio,
            }
            continue

        spent_l = float(raw["spent_list_usd"])
        held_l = held_by_prov[prov]
        over = (spent_l + held_l) > (ceil_list + 1e-9)
        providers[prov] = {
            "status": "ok",
            "g6": "red" if over else "green",
            "reason": None,
            "spent_list_usd": round(spent_l, 4),
            "spent_effective_usd": round(spent_l * ratio, 4),
            "held_list_usd": round(held_l, 4),
            "ceiling_list_usd": round(ceil_list, 4),
            "ceiling_effective_usd": round(ceil_eff, 4),
            "ratio": ratio,
        }

    return providers, claude_raw, res_map if res_err is None else {}


# ---- Selection & Routing ------------------------------------------------------------------------

def _norm_cause(cand):
    tid = cand.get("theme_id")
    if isinstance(tid, str) and tid.strip():
        return "theme:" + tid.strip().lower()
    sc = cand.get("shared_cause")
    if isinstance(sc, str) and sc.strip():
        return "cause:" + sc.strip().lower()
    return None


# Two findings of one cause merge only where they are equal outside the fields that never decide a route: the
# merged item is routed on its primary alone, so any routing flag a second finding carries (Ring 0, irreversible,
# money, a live system, a mode, a proposed route...) would otherwise ride the first one's build (S6's landing
# review, round 2, pick C: a list of what may differ, so a router field added later cannot be forgotten). The
# rest stay standalone; their theme_id or shared_cause still names the cause. Within one merge the item carries
# every finding's paths, so the Ring 0 and autofinish_exclude checks judge them all.
# The finding schema's descriptive fields (evolve_schema's FINDING) differ between any two scopes' findings and
# no route reads them (round 3). goal_ref stays routing: it ranks the item and fills goal slots. Cost and owner
# minutes merge to the largest member's, counted once.
NON_ROUTE_FIELDS = frozenset((
    "id", "scope", "action_id", "action_version", "title", "need", "evidence_refs", "paths", "found_by",
    "also_found_by", "est_list_usd", "owner_minutes", "date", "cycle", "theme_id", "shared_cause",
    "process_revision", "merged_finding_ids", "merged_scopes",
    "observation", "hypothesis", "counterevidence", "p_success", "intervention", "smallest_test",
    "source_freshness", "benefit_check", "observation_window", "size", "level", "maintenance_cost", "prior_ids",
    "supersedes", "status", "cooldown", "_est_default_member",
))


EST_DEFAULT_KEY = "_est_default_member"   # set by a merge: some member's estimate reads as the default


def _est_positive(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0


def _route_sig(cand):
    sig = {k: v for k, v in cand.items() if k not in NON_ROUTE_FIELDS}
    # a finding naming no paths is proposed (Ring 0 cannot be ruled out): it never takes another's paths
    sig["_names_paths"] = paths_readable(cand) and bool([p for p in (cand.get("paths") or []) if norm_path(p).strip("/")])
    sig["_target"] = cand.get("target_scope") or cand.get("scope")
    return json.dumps(sig, sort_keys=True, default=str)


def merge_shared_causes(candidates):
    """Merge non-confidential candidates sharing a cause across scopes, counting benefit/cost once."""
    groups = {}
    order = []
    merged_log = []
    out = []

    for c in candidates:
        c_copy = dict(c)
        if c_copy.get("privacy_class") == "confidential":
            c_copy["merged_finding_ids"] = [c_copy["id"]]
            c_copy["merged_scopes"] = [c_copy["scope"]]
            out.append(c_copy)
            continue
        key = _norm_cause(c_copy) if paths_readable(c_copy) else None
        if key:
            key = (key, _route_sig(c_copy))
        if not key:
            c_copy["merged_finding_ids"] = [c_copy["id"]]
            c_copy["merged_scopes"] = [c_copy["scope"]]
            out.append(c_copy)
            continue
        if key not in groups:
            c_copy["merged_finding_ids"] = [c_copy["id"]]
            c_copy["merged_scopes"] = [c_copy["scope"]]
            if not _est_positive(c_copy.get("est_list_usd")):
                c_copy[EST_DEFAULT_KEY] = True
            groups[key] = c_copy
            order.append(key)
        else:
            prim = groups[key]
            if c_copy["id"] not in prim["merged_finding_ids"]:
                prim["merged_finding_ids"].append(c_copy["id"])
            if c_copy["scope"] not in prim["merged_scopes"]:
                prim["merged_scopes"].append(c_copy["scope"])
            # Merge sample agreement arms and evidence refs without summing estimated cost twice
            also = list(prim.get("also_found_by") or [])
            for arm in [c_copy.get("found_by")] + list(c_copy.get("also_found_by") or []):
                if arm and arm != prim.get("found_by") and arm not in also:
                    also.append(arm)
            prim["also_found_by"] = also
            ev = list(prim.get("evidence_refs") or [])
            seen_ev = {(e.get("source"), e.get("path")) for e in ev if isinstance(e, dict)}
            for e in (c_copy.get("evidence_refs") or []):
                if isinstance(e, dict) and (e.get("source"), e.get("path")) not in seen_ev:
                    ev.append(e)
                    seen_ev.add((e.get("source"), e.get("path")))
            prim["evidence_refs"] = ev
            paths = list(prim.get("paths") or [])
            for pth in (c_copy.get("paths") or []):
                if pth not in paths:
                    paths.append(pth)
            prim["paths"] = paths
            for k in ("est_list_usd", "owner_minutes"):
                vals = [v for v in (prim.get(k), c_copy.get(k)) if isinstance(v, (int, float)) and not isinstance(v, bool)]
                if vals:
                    prim[k] = max(vals)
            # the router reads a missing or zero estimate as its route's default: a member that read so keeps the
            # merged forecast at that default at least (S6's third landing, round 1)
            if not _est_positive(c_copy.get("est_list_usd")):
                prim[EST_DEFAULT_KEY] = True

    for k in order:
        prim = groups[k]
        out.append(prim)
        if len(prim["merged_finding_ids"]) > 1:
            merged_log.append({
                "primary_finding_id": prim["id"],
                "merged_finding_ids": list(prim["merged_finding_ids"]),
                "merged_scopes": list(prim["merged_scopes"]),
                "cause": k[0],
            })
    return out, merged_log


def _repo_policy(common, cand):
    """Whether the target repo resolves, and its workflow.json lists when available."""
    repo_val = cand.get("repo")
    repo_path = None
    if repo_val:
        p = Path(str(repo_val)).expanduser()
        repo_path = p if p.is_absolute() else (Path(common.PROJECTS) / p)
    elif cand.get("target_scope"):
        cand_p = Path(common.PROJECTS) / str(cand["target_scope"])
        if (cand_p / ".git").exists():
            repo_path = cand_p

    # Fails closed (the landing review): a repo that does not resolve is not buildable unattended.
    # The contract's `physical:` line and a candidate's `physical` key are not read: the field retired
    # on 2026-11-07, as dispatch's `physical_ok` did (wharf-runs' CHANGELOG); dispatch's budget, scope and
    # lock gates, pickup seed's workflow opt-in and checkpoint's live-write regexes (where a repo has them)
    # still judge the build.
    repo_ok = bool(repo_path and repo_path.is_dir())

    exclude_prefixes = ()
    leak_prefixes = ()
    if repo_path and (repo_path / ".claude" / "workflow.json").is_file():
        try:
            wf = json.loads((repo_path / ".claude" / "workflow.json").read_text(encoding="utf-8"))
            exclude_prefixes = tuple(wf.get("autofinish_exclude") or ())
            leak_prefixes = tuple(wf.get("autofinish_leaks") or ())
        except (OSError, ValueError, AttributeError):
            # A torn workflow.json lands everything held: the empty prefix matches every path.
            exclude_prefixes = ("",)
            # and every path reads as an autofinish_leaks one (Ring 0: proposed, never built)
            leak_prefixes = ("",)

    return repo_ok, exclude_prefixes, leak_prefixes


def _touches_ring0(cand, leak_prefixes):
    if cand.get("ring0") is True or not paths_readable(cand):
        return True
    paths = [norm_path(p) for p in (cand.get("paths") or [])]
    for p in paths:
        if path_hits(p, RING0_PREFIXES):
            return True
        if leak_prefixes and path_hits(p, leak_prefixes):
            return True
    return False


def _touches_autofinish_exclude(cand, exclude_prefixes):
    if cand.get("autofinish_exclude") is True or not paths_readable(cand):
        return True
    paths = [norm_path(p) for p in (cand.get("paths") or [])]
    if not exclude_prefixes:
        return False
    for p in paths:
        if path_hits(p, exclude_prefixes):
            return True
    return False


def _paths_overlap(paths_a, paths_b):
    if not paths_a or not paths_b:
        return False
    norm_a = [norm_path(p).strip("/") for p in paths_a if norm_path(p).strip("/")]
    norm_b = [norm_path(p).strip("/") for p in paths_b if norm_path(p).strip("/")]
    for a in norm_a:
        for b in norm_b:
            if a == b or a.startswith(b + "/") or b.startswith(a + "/"):
                return True
    return False


def _is_urgent_fix(cand):
    if any(bool(cand.get(k)) for k in ("p0", "security", "broken_check")):
        return True
    return str(cand.get("outcome_class") or "").lower() in ("p0", "security", "broken_check", "safety")


def _is_maintenance(cand):
    if _is_urgent_fix(cand):
        return True
    oc = str(cand.get("outcome_class") or "").lower()
    if oc in MAINTENANCE_CLASSES:
        return True
    lens = str(cand.get("lens") or "").lower()
    return lens in ("reliability", "hygiene", "security", "conformance", "maintenance")


def _evidence_total(cand):
    total = 0
    for e in (cand.get("evidence_refs") or []):
        if isinstance(e, dict) and isinstance(e.get("count"), int):
            total += max(0, e["count"])
    return total


def _error_budget_breached(ns_info, scope):
    eb = (ns_info.get("error_budgets") or {}).get(scope)
    if eb is None:
        return False
    if isinstance(eb, bool):
        return not eb
    if isinstance(eb, (int, float)):
        return eb <= 0
    if isinstance(eb, dict):
        if eb.get("breached") is True:
            return True
        rem = eb.get("remaining")
        if isinstance(rem, (int, float)) and not isinstance(rem, bool) and rem <= 0:
            return True
    return False


def _login_headroom_pct(meta):
    env_v = os.environ.get("PORTFOLIO_HEADROOM_PCT")
    if env_v is not None:
        try:
            return float(env_v)
        except ValueError:
            return 0.0
    if isinstance(meta, dict) and isinstance(meta.get("login_headroom_pct"), (int, float)):
        return float(meta["login_headroom_pct"])
    acct_json = os.environ.get("PORTFOLIO_ACCOUNT_JSON")
    if acct_json:
        try:
            rows = json.loads(Path(acct_json).read_text(encoding="utf-8"))
            if isinstance(rows, dict):
                rows = rows.get("accounts") or rows.get("rows") or []
            vals = []
            for r in rows:
                if isinstance(r, dict):
                    if isinstance(r.get("headroom_pct"), (int, float)):
                        vals.append(float(r["headroom_pct"]))
                    elif isinstance(r.get("week_pct"), (int, float)):
                        vals.append(100.0 - float(r["week_pct"]))
            if vals:
                return max(vals)
        except (OSError, ValueError):
            return 0.0
    # Nothing read: unknown, which parks a launch (fails closed; the landing review). Before S7
    # hands the plan a headroom, no build or sounding starts.
    return None


def _studio_brake_active():
    override = os.environ.get("PORTFOLIO_BRAKE_FILE")
    if override is not None:
        return bool(override) and Path(override).expanduser().exists()
    return (Path.home() / ".studio-brake").exists()


def _load_retired_asks(common):
    """{ask: action_id credited with retiring it}. Keyed by action, so a same-cycle re-run of the
    candidate that holds the credit still reads its own asks as uncredited (the landing review's
    round 2); a legacy `retired` list reads as credited to no action."""
    p = plumb_evolve_dir(common) / "retired-asks.json"
    if not p.is_file():
        return {}, p, False
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(d, dict) and isinstance(d.get("credits"), dict):
            return {str(k): (str(v) if v else None) for k, v in d["credits"].items()}, p, False
        if isinstance(d, dict) and isinstance(d.get("retired"), list):
            return {str(x): None for x in d["retired"]}, p, False
    except (OSError, ValueError):
        pass
    # Present but unreadable or of another shape: every ask reads as credited (burden-class candidates park)
    # and the file is never saved over, so no credit is lost or counted twice (S6's landing review, pick B).
    return {}, p, True


def _save_retired_asks(path, credits):
    atomic_write_json(path, {"credits": {k: credits[k] for k in sorted(credits)}})


def _rank_key(cand, goals):
    gref = cand.get("goal_ref")
    g = goals.get(str(gref)) if gref else None
    has_goal = 0 if g is not None else (0 if _is_urgent_fix(cand) else 1)
    g_prio = float(g["priority"]) if g is not None else (0.0 if _is_urgent_fix(cand) else 9999.0)
    urgent_rank = 0 if _is_urgent_fix(cand) else 1
    agreement = 1 + len(cand.get("also_found_by") or [])
    repeats = _evidence_total(cand)
    cost = float(cand.get("est_list_usd") or 0.0)
    mins = float(cand.get("owner_minutes") or 0.0)
    return (urgent_rank, has_goal, g_prio, -agreement, -repeats, cost, mins, str(cand.get("id") or ""))


def run_portfolio(common, sextant_bin, candidates_data, cycle=None, now_dt=None, rule_only=False):
    """Core stateless portfolio selector (and rule-only fallback when rule_only=True)."""
    now_dt = now_dt or parse_now()
    now_str = iso_utc(now_dt)
    if isinstance(candidates_data, list):
        raw_cands = candidates_data
        meta = {}
    elif isinstance(candidates_data, dict):
        raw_cands = candidates_data.get("candidates") or []
        meta = candidates_data
    else:
        raise PortfolioError("candidates input must be a JSON object or list", code=2)

    cycle = cycle or meta.get("cycle") or cycle_of(now_dt)
    mon, _ = cycle_bounds(cycle)
    first_cycle_of_month = (1 <= mon.day <= 7)

    if rule_only:
        ns_info = {
            "strategic": False,
            "unusable": False,
            "revision": None,
            "why": "sextant not installed (aurora rule-only routing)",
            "memo_line": "Sextant is not installed: routing by rule alone, strategic allocation is blocked.",
            "caps": dict(DEFAULT_CAPS),
            "weekly_ceilings": {p: {"usd": u, "unit": un, "ratio_key": rk} for p, u, un, rk in PROVIDERS},
            "goals": {},
            "non_goals": [],
            "error_budgets": {},
            "confidential_reservation": None,
            "doc": None,
        }
    else:
        ns_info = read_north_star_via_verb(sextant_bin)

    # Step 1: filter reconciled skips if passed inline
    reconciled_ids = {
        r.get("action_id") for r in (meta.get("reconciled_out") or []) if isinstance(r, dict) and r.get("action_id")
    }
    active_cands = [c for c in raw_cands if isinstance(c, dict) and c.get("action_id") not in reconciled_ids]
    replanned = frozenset(str(c.get("action_id")) for c in active_cands if c.get("action_id"))

    providers, claude_raw, res_now = evaluate_providers(common, ns_info, cycle, now_str, replanned)
    g6 = "green" if all(p["g6"] == "green" for p in providers.values()) else "red"

    # Step 2: merge shared causes across scopes
    merged_cands, merged_log = merge_shared_causes(active_cands)

    # Sort all candidates by goal rank before applying caps so higher-ranked candidates win slots
    goals = ns_info["goals"] if ns_info["strategic"] else {}
    ranked = sorted(merged_cands, key=lambda c: _rank_key(c, goals))

    brake = _studio_brake_active()
    headroom_pct = _login_headroom_pct(meta)
    open_prs = set(str(x) for x in (meta.get("open_auto_pr_repos") or []))
    retired_asks, retired_asks_path, ledger_unread = _load_retired_asks(common)
    # Asks a candidate would retire, credited only once its final route starts something (build, sound,
    # or a held pin PR; STARTING_ROUTES): a credit
    # kept for a parked candidate shut it out for good (the landing review).
    tentative_credit = {}

    caps = ns_info["caps"]
    builds_max = int(caps.get("builds_per_week", 3))
    builds_usd_max = float(caps.get("builds_usd_list_per_week", 45.0))
    soundings_max = int(caps.get("soundings_per_week", 2))
    control_slots = int(caps.get("control_slots_per_week", 1))

    builds_count = 0
    builds_usd = 0.0
    soundings_count = 0
    selected_build_repos = set()
    selected_build_paths = {}  # repo -> list of paths lists

    # Track running held forecast during this selection pass
    pass_forecast_by_prov = {"claude": 0.0, "codex": 0.0, "gemini": 0.0}
    new_reservations = []

    routes = {r: [] for r in ("build", "sound", "pin", "propose", "park", "kill")}
    items = []

    non_goals_lower = {str(ng).strip().lower() for ng in (ns_info.get("non_goals") or []) if str(ng).strip()}

    for cand in ranked:
        aid = str(cand.get("action_id") or "")
        fid = str(cand.get("id") or "")
        scope = str(cand.get("scope") or "")
        tscope = str(cand.get("target_scope") or scope)
        title = str(cand.get("title") or cand.get("need") or fid)
        need = str(cand.get("need") or title)
        prov = str(cand.get("provider") or "claude").lower()
        if prov not in providers:
            prov = "claude"
        prop_route = str(cand.get("proposed_route") or "park")
        urgent = _is_urgent_fix(cand)
        maint = _is_maintenance(cand)
        gref = cand.get("goal_ref")
        g_obj = goals.get(str(gref)) if gref else None

        def emit(route, reason, lands=None, wake_when=None, expiry=None, cooldown=None, forecast=0.0):
            rec = {
                "action_id": aid,
                "finding_id": fid,
                "merged_finding_ids": list(cand.get("merged_finding_ids") or [fid]),
                "merged_scopes": list(cand.get("merged_scopes") or [scope]),
                "scope": scope,
                "target_scope": tscope,
                "title": title,
                "need": need,
                "route": route,
                "lands": lands,
                "provider": prov,
                "arm": str(cand.get("arm") or route),
                "forecast_list_usd": round(float(forecast), 4),
                "goal_ref": gref if g_obj else None,
                "goal_priority": g_obj["priority"] if g_obj else None,
                "displaces": None,
                "control_slot": False,
                "wake_when": wake_when,
                "expiry": expiry,
                "cooldown_days": cooldown,
                "reason": reason,
            }
            routes[route].append(rec)
            items.append(rec)
            if route not in STARTING_ROUTES:
                tentative_credit.pop(aid, None)
            return rec

        # Non-goals check
        if non_goals_lower and (tscope.lower() in non_goals_lower or str(cand.get("theme_id") or "").lower() in non_goals_lower):
            emit("park", "area listed in North Star non_goals", wake_when="non_goal_removed",
                 expiry=(mon + datetime.timedelta(days=90)).isoformat())
            continue

        #Confidential privacy boundary: never cross-scope build without review
        if cand.get("privacy_class") == "confidential" and tscope != scope:
            emit("propose", "confidential finding cannot target another scope unattended")
            continue

        # Burden accounting predicate (recurring decision class)
        if cand.get("recurring_decision_class") and not (
            urgent or cand.get("urgent_money") or cand.get("urgent_deadline")
        ):
            retires = [str(x).strip() for x in (cand.get("retires_asks") or []) if str(x).strip()]
            obs = str(cand.get("retirement_observation") or "").strip()
            claimed = set().union(*tentative_credit.values()) if tentative_credit else set()
            uncredited = [] if ledger_unread else [
                x for x in dict.fromkeys(retires)
                if (x not in retired_asks or retired_asks[x] == aid) and x not in claimed]
            if ledger_unread:
                emit(
                    "park",
                    "burden accounting: the ask credit ledger %s does not read; every ask counts as credited"
                    % retired_asks_path,
                    wake_when="burden_retirement_named",
                    expiry=(mon + datetime.timedelta(days=28)).isoformat(),
                )
                continue
            if len(uncredited) < 2 or not obs:
                emit(
                    "park",
                    "burden accounting: recurring decision class must name >= 2 uncredited historical asks "
                    "retired and how their removal will be observed",
                    wake_when="burden_retirement_named",
                    expiry=(mon + datetime.timedelta(days=28)).isoformat(),
                )
                continue
            tentative_credit[aid] = set(uncredited[:2])

        # Kill route: kill criterion met / owner "never" / unanswered exit case 2w, EXCEPT live venture end -> propose
        if prop_route == "kill" or cand.get("kill_criterion_met") or cand.get("owner_never") or cand.get("exit_unanswered_weeks", 0) >= 2:
            if cand.get("live_venture_end") or cand.get("venture_end"):
                emit("propose", "ending a live venture is always an owner decision (propose)")
            else:
                emit("kill", "kill criterion met; 90-day cooldown", cooldown=90)
            continue

        # Pin route (model, effort, agent, reviewer, rule pin)
        if prop_route == "pin" or str(cand.get("outcome_class") or "") == "pin":
            emit("pin", "held pin PR for model/effort/rule adjustment")
            continue

        # Monthly strategy rung
        if str(cand.get("lens") or "").lower() == "strategy" and not urgent and not first_cycle_of_month:
            emit(
                "park",
                "strategy rung runs on the month's first cycle",
                wake_when="first_cycle_of_month",
                expiry=(mon + datetime.timedelta(days=35)).isoformat(),
            )
            continue

        # Strategic gate: without usable strategic North Star, non-maintenance items cannot build or sound
        if not ns_info["strategic"] and not maint:
            if prop_route == "propose" and (cand.get("irreversible_urgent") or cand.get("urgent_money")):
                emit("propose", "urgent owner decision while strategic allocation is blocked")
            else:
                emit(
                    "park",
                    f"strategic allocation blocked ({ns_info['why']})",
                    wake_when="north_star_ready",
                    expiry=(mon + datetime.timedelta(days=28)).isoformat(),
                )
            continue

        # Irreversible / money / live system / third party / venture start or end / two good options -> propose
        if (
            not cand.get("reversible", False)
            or cand.get("spends_money")
            or cand.get("live_system")
            or cand.get("third_party")
            or cand.get("venture_start")
            or cand.get("venture_end")
            or cand.get("live_venture_end")
            or (len(cand.get("alternatives") or []) >= 1 and not cand.get("auto_activatable", True) and prop_route == "propose")
        ):
            emit("propose", "requires owner judgement (irreversible, live, money, venture, or trade-off)")
            continue

        repo_ok, exclude_prefixes, leak_prefixes = _repo_policy(common, cand)
        if _touches_ring0(cand, leak_prefixes):
            emit("propose", "touches a Ring-0 path: routed to held owner proposal, never built unattended")
            continue

        # Error budget freeze on live scopes
        if _error_budget_breached(ns_info, tscope) and not urgent:
            emit(
                "park",
                f"4-week error budget breached on {tscope} — {WAIT_WORDS}",
                wake_when=f"error_budget_green:{tscope}",
                expiry=(mon + datetime.timedelta(days=28)).isoformat(),
            )
            continue

        # Insufficient evidence check (n < 5 where non-urgent statistical claim)
        if cand.get("requires_min_n") and _evidence_total(cand) < 5 and not urgent:
            emit(
                "park",
                f"evidence count {_evidence_total(cand)} < 5",
                wake_when="evidence_n_at_least_5",
                expiry=(mon + datetime.timedelta(days=56)).isoformat(),
            )
            continue

        # Unusable North Star blocks unattended launches (caps/ceilings cannot be trusted)
        if ns_info["unusable"]:
            if urgent:
                emit("propose", f"North Star unusable ({ns_info['why']}); urgent fix surfaced for owner")
            else:
                emit(
                    "park",
                    f"North Star unusable ({ns_info['why']}) — {WAIT_WORDS}",
                    wake_when="north_star_fixed",
                    expiry=(mon + datetime.timedelta(days=14)).isoformat(),
                )
            continue

        # Host brake & login headroom constraints on starting launches (build / sound)
        wants_sound = (
            prop_route == "sound"
            or cand.get("capitalize_as") == "sounding"
            or (cand.get("kind") == "strength" and cand.get("capitalize_as") == "sounding")
            or bool(cand.get("hardest_unknown"))
        ) and not rule_only

        if wants_sound or prop_route in ("build", "sound") or (cand.get("auto_constructible") and cand.get("acceptance_check")):
            if brake:
                emit(
                    "park",
                    f"host .studio-brake is set — {WAIT_WORDS}",
                    wake_when="studio_brake_cleared",
                    expiry=(mon + datetime.timedelta(days=14)).isoformat(),
                )
                continue
            if headroom_pct is None or headroom_pct < 25.0:
                emit(
                    "park",
                    ("login headroom unread" if headroom_pct is None
                     else f"login headroom {headroom_pct:.1f}% < 25%") + f" — {WAIT_WORDS}",
                    wake_when="login_headroom_25pct",
                    expiry=(mon + datetime.timedelta(days=7)).isoformat(),
                )
                continue

        # Sounding route
        if wants_sound:
            forecast = float(cand.get("est_list_usd") or DEFAULT_SOUND_FORECAST_USD)
            if forecast <= 0:
                forecast = DEFAULT_SOUND_FORECAST_USD
            if cand.get(EST_DEFAULT_KEY):
                forecast = max(forecast, DEFAULT_SOUND_FORECAST_USD)
            if soundings_count >= soundings_max:
                emit(
                    "park",
                    f"soundings cap reached ({soundings_count} of {soundings_max}) — {WAIT_WORDS}",
                    wake_when="sounding_slot_free",
                    expiry=(mon + datetime.timedelta(days=14)).isoformat(),
                )
                continue
            p_state = providers[prov]
            if p_state["status"] != "ok":
                emit(
                    "park",
                    f"provider {prov} week spend unknown ({p_state['reason']}) — {WAIT_WORDS}",
                    wake_when=f"provider_readable:{prov}",
                    expiry=(mon + datetime.timedelta(days=7)).isoformat(),
                )
                continue
            projected = p_state["spent_list_usd"] + p_state["held_list_usd"] + pass_forecast_by_prov[prov] + forecast
            if projected > p_state["ceiling_list_usd"] + 1e-9:
                emit(
                    "park",
                    f"provider {prov} ceiling exceeded (${projected:.2f} > ${p_state['ceiling_list_usd']:.2f} list) — {WAIT_WORDS}",
                    wake_when=f"provider_headroom:{prov}",
                    expiry=(mon + datetime.timedelta(days=7)).isoformat(),
                )
                continue
            soundings_count += 1
            pass_forecast_by_prov[prov] += forecast
            new_reservations.append({
                "action_id": aid,
                "cycle": cycle,
                "provider": prov,
                "arm": str(cand.get("arm") or "sound"),
                "forecast_usd": round(forecast, 4),
                "actual_usd": None,
                "at": now_str,
                "state": "held",
            })
            emit("sound", "admitted to sounding queue within D1 and provider ceiling", forecast=forecast)
            continue

        # Ring 0 is judged on paths; a finding that names none cannot be shown off Ring 0, so it is
        # never built unattended (the landing review's pick A, until the finding schema carries paths).
        if not [p for p in (cand.get("paths") or []) if norm_path(p).strip("/")] and (
            prop_route == "build" or (cand.get("auto_constructible") and cand.get("acceptance_check"))
        ):
            emit("propose", "names no paths, so Ring 0 cannot be ruled out: an owner proposal, never built unattended")
            continue

        # Build route predicate check
        mode = str(cand.get("mode") or "dnd").lower()
        has_check = bool(str(cand.get("acceptance_check") or "").strip()) and str(cand.get("acceptance_check")).strip().lower() != "none"
        can_build = (
            has_check
            and bool(cand.get("reversible"))
            and bool(cand.get("auto_constructible"))
            and repo_ok
            and mode not in ("ask", "hold", "manual")
        )
        if can_build:
            forecast = float(cand.get("est_list_usd") or DEFAULT_BUILD_FORECAST_USD)
            if forecast <= 0:
                forecast = DEFAULT_BUILD_FORECAST_USD
            if cand.get(EST_DEFAULT_KEY):
                forecast = max(forecast, DEFAULT_BUILD_FORECAST_USD)
            repo_key = Path(str(cand["repo"])).name if cand.get("repo") else tscope
            if repo_key in open_prs or tscope in open_prs or cand.get("open_auto_pr"):
                emit(
                    "park",
                    f"one open auto-PR per repo ({repo_key}) — {WAIT_WORDS}",
                    wake_when=f"repo_auto_pr_merged:{repo_key}",
                    expiry=(mon + datetime.timedelta(days=14)).isoformat(),
                )
                continue
            c_paths = cand.get("paths") or []
            prev_sets = selected_build_paths.get(repo_key, [])
            overlap = bool(prev_sets) and (
                not c_paths or any((not prev_p) or _paths_overlap(c_paths, prev_p) for prev_p in prev_sets)
            )
            if overlap:
                emit(
                    "park",
                    f"overlapping paths in {repo_key} — {WAIT_WORDS}",
                    wake_when=f"paths_free:{repo_key}",
                    expiry=(mon + datetime.timedelta(days=14)).isoformat(),
                )
                continue
            if builds_count >= builds_max:
                emit(
                    "park",
                    f"builds cap reached ({builds_count} of {builds_max}) — {WAIT_WORDS}",
                    wake_when="build_slot_free",
                    expiry=(mon + datetime.timedelta(days=14)).isoformat(),
                )
                continue
            if (builds_usd + forecast) > (builds_usd_max + 1e-9):
                emit(
                    "park",
                    f"builds weekly spend cap reached (${builds_usd + forecast:.2f} > ${builds_usd_max:.2f} list) — {WAIT_WORDS}",
                    wake_when="build_budget_reset",
                    expiry=(mon + datetime.timedelta(days=14)).isoformat(),
                )
                continue
            p_state = providers[prov]
            if p_state["status"] != "ok":
                emit(
                    "park",
                    f"provider {prov} week spend unknown ({p_state['reason']}) — {WAIT_WORDS}",
                    wake_when=f"provider_readable:{prov}",
                    expiry=(mon + datetime.timedelta(days=7)).isoformat(),
                )
                continue
            projected = p_state["spent_list_usd"] + p_state["held_list_usd"] + pass_forecast_by_prov[prov] + forecast
            if projected > p_state["ceiling_list_usd"] + 1e-9:
                emit(
                    "park",
                    f"provider {prov} ceiling exceeded (${projected:.2f} > ${p_state['ceiling_list_usd']:.2f} list) — {WAIT_WORDS}",
                    wake_when=f"provider_headroom:{prov}",
                    expiry=(mon + datetime.timedelta(days=7)).isoformat(),
                )
                continue

            # no landing road holds an autofinish_exclude path since the owner's word of 2026-12-05: it lands with
            # review-gate's top-tier review; a torn workflow.json or unread paths still hold (no-typed-finish's review)
            gated = _touches_autofinish_exclude(cand, exclude_prefixes)
            lands = "held" if exclude_prefixes == ("",) or not paths_readable(cand) else "auto"
            builds_count += 1
            builds_usd += forecast
            selected_build_repos.add(repo_key)
            selected_build_paths.setdefault(repo_key, []).append(c_paths)
            pass_forecast_by_prov[prov] += forecast
            new_reservations.append({
                "action_id": aid,
                "cycle": cycle,
                "provider": prov,
                "arm": str(cand.get("arm") or "build"),
                "forecast_usd": round(forecast, 4),
                "actual_usd": None,
                "at": now_str,
                "state": "held",
            })
            emit(
                "build",
                "eligible unattended build" + (" (lands held: config or paths unread)" if lands == "held"
                                                else " (top-tier review: autofinish_exclude)" if gated else ""),
                lands=lands,
                forecast=forecast,
            )
            continue

        # Fallback: propose if owner decision needed & non-parkable, else park
        if prop_route == "propose":
            emit("propose", "routed to owner memo decision")
        else:
            emit(
                "park",
                "outside unattended build predicates" + ("" if repo_ok else " (target repo does not resolve)"),
                wake_when=str(cand.get("wake_when") or "predicates_met"),
                expiry=(mon + datetime.timedelta(days=28)).isoformat(),
            )

    # Step 7: Control slot — 1 eligible reversible build/week routed to `propose` (never P0/security/broken-check)
    control_info = None
    # Only while the memo has room: a control item past the 5-decision cap was parked, neither built
    # nor put to the owner, while the plan still named it the control (the landing review's round 2).
    if control_slots > 0 and routes["build"] and len(routes["propose"]) + control_slots <= 5:
        cand_by_aid = {str(c.get("action_id")): c for c in ranked}
        eligible_builds = [
            b for b in routes["build"]
            if not _is_urgent_fix(cand_by_aid.get(b["action_id"], {}))
            and not str(b.get("arm") or "").startswith(("challenger", "meta"))
            # never a build whose ask claim already parked another candidate this pass
            and b["action_id"] not in tentative_credit
        ]
        if eligible_builds:
            eligible_builds.sort(
                key=lambda b: hashlib.sha256(f"{cycle}:{b['action_id']}".encode("utf-8")).hexdigest()
            )
            picked = eligible_builds[:control_slots]
            picked_ids = {b["action_id"] for b in picked}
            routes["build"] = [b for b in routes["build"] if b["action_id"] not in picked_ids]
            new_reservations = [r for r in new_reservations if r["action_id"] not in picked_ids]
            for b in picked:
                pass_forecast_by_prov[b["provider"]] = max(
                    0.0, pass_forecast_by_prov[b["provider"]] - b["forecast_list_usd"]
                )
                b["route"] = "propose"
                b["control_slot"] = True
                b["lands"] = None
                b["reason"] = "build-delay counterfactual control slot (rerouted from build to propose)"
                routes["propose"].append(b)
            control_info = {
                "action_id": picked[0]["action_id"],
                "finding_id": picked[0]["finding_id"],
                "from_route": "build",
                "to_route": "propose",
            }

    # Cap memo decisions (`propose`) at 5; overflow lower-ranked items to `park`
    if len(routes["propose"]) > 5:
        kept = routes["propose"][:5]
        overflow = routes["propose"][5:]
        routes["propose"] = kept
        for ov in overflow:
            ov["route"] = "park"
            ov["wake_when"] = "decision_slot_free"
            ov["expiry"] = (mon + datetime.timedelta(days=14)).isoformat()
            ov["reason"] = "overflow past the 5-decision memo cap"
            routes["park"].append(ov)

    # Persist new held reservations and newly credited retired asks
    if new_reservations:
        append_reservations(common, new_reservations)
    for prov, add_f in pass_forecast_by_prov.items():
        if add_f > 0 and providers[prov]["status"] == "ok":
            providers[prov]["held_list_usd"] = round(providers[prov]["held_list_usd"] + add_f, 4)
    started = {b["action_id"] for r in STARTING_ROUTES for b in routes[r]}
    newly_retired = {}
    for a, asks in tentative_credit.items():
        if a in started:
            for x in asks:
                if retired_asks.get(x) != a:
                    newly_retired[x] = a
    # A credit held by an action this pass planned again and no longer starts is given back, as its
    # reservation is released below: a parked proposal counts zero (the landing review's round 3).
    # A replanned action has no start row, or reconcile would have taken it out before this pass.
    dropped = {x for x, a in retired_asks.items() if a in replanned and a not in started}
    if (newly_retired or dropped) and not ledger_unread:
        kept = {x: a for x, a in retired_asks.items() if x not in dropped}
        _save_retired_asks(retired_asks_path, {**kept, **newly_retired})
    # Release this cycle's held rows of actions this pass planned again and no longer starts.
    released = []
    for (r_aid, r_cyc), r in sorted((res_now or {}).items()):
        if r_cyc == cycle and r.get("state") == "held" and r_aid in replanned and r_aid not in started:
            rel = dict(r)
            rel["state"] = "released"
            rel["at"] = now_str
            released.append(rel)
    if released:
        append_reservations(common, released)

    # Step 6: Displacement & non-scalar goal trade-offs & framework share
    parked_queue = list(routes["park"])
    for idx, comm in enumerate(routes["build"] + routes["sound"] + routes["pin"] + routes["propose"]):
        if parked_queue:
            nxt = parked_queue[min(idx, len(parked_queue) - 1)]
            comm["displaces"] = f"{nxt['finding_id']}: {nxt['title']}"
        else:
            comm["displaces"] = "none"

    goal_tradeoffs = []
    for gid, g in sorted(goals.items(), key=lambda kv: float(kv[1]["priority"])):
        committed = [i["finding_id"] for i in items if i["goal_ref"] == gid and i["route"] in ("build", "sound", "pin", "propose")]
        waiting = [i["finding_id"] for i in items if i["goal_ref"] == gid and i["route"] == "park"]
        goal_tradeoffs.append({
            "goal_id": gid,
            "outcome": g["outcome"],
            "priority": g["priority"],
            "committed": committed,
            "waiting": waiting,
        })

    fleet_l = float(claude_raw.get("fleet_list_usd") or 0.0) if claude_raw.get("status") == "ok" else 0.0
    fw_l = float(claude_raw.get("framework_list_usd") or 0.0) if claude_raw.get("status") == "ok" else 0.0
    if fleet_l <= 0:
        fw_names = _framework_names(common)
        committed_all = [i for i in items if i["route"] in ("build", "sound", "pin", "propose")]
        fleet_l = sum(float(i["forecast_list_usd"]) for i in committed_all)
        fw_l = sum(
            float(i["forecast_list_usd"]) for i in committed_all
            if i["target_scope"] in fw_names
        )
    fw_ratio = round(fw_l / fleet_l, 4) if fleet_l > 0 else 0.0

    return {
        "version": 1,
        "cycle": cycle,
        "at": now_str,
        "mode": "rule_only" if rule_only else "portfolio",
        "north_star": {
            "revision": ns_info["revision"],
            "strategic": ns_info["strategic"],
            "unusable": ns_info["unusable"],
            "why": ns_info["why"],
            "memo_line": ns_info["memo_line"],
            "caps": caps,
        },
        "providers": providers,
        "g6": g6,
        "framework_share": {
            "ratio": fw_ratio,
            "pct": round(fw_ratio * 100.0, 1),
            "framework_list_usd": round(fw_l, 4),
            "fleet_list_usd": round(fleet_l, 4),
            "note": "printed weekly with displacement, no reservation (D26)",
        },
        "goal_tradeoffs": goal_tradeoffs,
        "merged": merged_log,
        "control_slot": control_info,
        "decisions_cap": 5,
        "routes": routes,
        "items": items,
    }
