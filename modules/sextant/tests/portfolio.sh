#!/usr/bin/env bash
# sextant portfolio (Evolve S6): North Star via S4's verb, shared-cause merge, hard constraints,
# 6-route predicates, 3-provider ceiling meter & RESERVATION ledger, displacement, control slot.
# Scratch dirs only; no network, no model, any OS.
#   bash modules/sextant/tests/portfolio.sh
set -u
D="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT

export HOME="$T/h"
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
unset NORTH_STAR CLAUDE_UNATTENDED REGATTA_UNATTENDED WEEKLY_RUN
unset PORTFOLIO_NOW PORTFOLIO_BRAKE_FILE PORTFOLIO_HEADROOM_PCT PORTFOLIO_ACCOUNT_JSON
unset EVOLVE_RATES EVOLVE_RESERVATIONS EVOLVE_AGY_LOG EVOLVE_GATE_LOG EVOLVE_RUN_RECORDS
unset USAGE_DATA HARNESS_RUNS_DIR PLUMB_STATE
mkdir -p "$HOME" "$T/cfg/regatta" "$T/cfg/sextant" "$T/logs/fixhost/calls" "$T/proj" "$T/plumb"
# Headroom is read from the plan's input; unread, every launch parks (fails closed, its own case below).
export PORTFOLIO_HEADROOM_PCT=100
printf '%s\n' "$T/logs" > "$T/cfg/regatta/log-dir"
printf '%s\n' "$T/proj" > "$T/cfg/regatta/projects"
export REGATTA_CONFIG="$T/cfg" PLUMB_STATE="$T/plumb" COST_RATIO="$T/ratio.json"
printf '{"providers": {"anthropic": {"ratio": 0.02, "week_ending": "2026-11-01"}, "codex": {"ratio": 0.075, "week_ending": "2026-11-01"}, "agy-gemini": {"ratio": 0.05, "week_ending": "2026-11-01"}}}\n' > "$T/ratio.json"

python3 - "$D" "$T" <<'PY'
import ast
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

D = Path(sys.argv[1])
T = Path(sys.argv[2])
SEXTANT = D / "bin" / "sextant"
PORTFOLIO_LIB = D / "lib" / "portfoliolib.py"

sys.path.insert(0, str(D / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, find_core.hooks())
import common  # noqa: E402
import portfoliolib  # noqa: E402

AURORA_LIB = D.parent / "aurora" / "lib"
HAS_SCHEMA = (AURORA_LIB / "evolve_schema.py").is_file()
if HAS_SCHEMA:
    sys.path.insert(0, str(AURORA_LIB))
    import evolve_schema  # noqa: E402

fails = 0

# usage-report's own columns, read from plumb's tool where it is beside this module (the fixtures
# invented `cost_usd` once, and the meter read nothing real: the landing review).
UR = D.parent / "plumb" / "bin" / "usage-report"
FIELDS = None
if UR.is_file():
    for node in ast.walk(ast.parse(UR.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "FIELDS" for t in node.targets):
            FIELDS = ast.literal_eval(node.value)
FIELDS = FIELDS or ["day", "host", "source", "session", "title", "project", "model", "effort", "skill", "agent",
                    "entry", "calls", "input", "output", "cache_read", "cache_write_5m", "cache_write_1h",
                    "calls_over_200k", "calls_over_400k", "cost", "first", "last", "account", "branch"]


def usage_csv(path, rows):
    """rows: (day, branch, skill, title, project, cost) as usage-report writes them."""
    import csv as _csv
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = _csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        for day, branch, skill, title, project, cost in rows:
            row = {k: "" for k in FIELDS}
            row.update(day=day, branch=branch, skill=skill, title=title, project=project, cost=cost, entry="cli")
            w.writerow(row)


def check(got, want, label):
    global fails
    if got == want:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label}: expected [{want!r}] got [{got!r}]")
        fails += 1


def has(haystack, needle, label):
    global fails
    if needle in str(haystack):
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label}: missing [{needle!r}] in [{haystack!r}]")
        fails += 1


def mk_cand(idx, **kw):
    aid = kw.pop("action_id", f"{idx:016x}")
    base = {
        "id": f"f-{idx}",
        "action_id": aid,
        "scope": "alpha",
        "target_scope": "alpha",
        "privacy_class": "open",
        "kind": "gap",
        "lens": "delivery",
        "outcome_class": "feature",
        "title": f"Candidate {idx}",
        "need": f"Need {idx}",
        "proposed_route": "build",
        "reversible": True,
        "auto_constructible": True,
        "acceptance_check": "bash tests/check.sh",
        "mode": "dnd",
        "provider": "claude",
        "arm": "builder",
        "est_list_usd": 10.0,
        "owner_minutes": 3,
        "found_by": "fable",
        "also_found_by": [],
        "evidence_refs": [{"source": "commits", "path": "x", "count": 6}],
        "paths": [f"src/mod_{idx}.py"],
    }
    base.update(kw)
    # the target repo resolves (_repo_policy fails closed on one that does not; the retired
    # `physical` key the fixture once carried no longer stands in for it)
    _repo = Path(str(base["repo"])) if base.get("repo") else Path(str(base.get("target_scope") or base["scope"]))
    if not _repo.is_absolute():
        (T / "proj" / _repo / ".git").mkdir(parents=True, exist_ok=True)
    return base


def cli(*args, env_extra=None):
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    return subprocess.run([sys.executable, str(SEXTANT), *args], capture_output=True, text=True, env=env)


print("North Star read strictly through S4's verb")
tree = ast.parse(PORTFOLIO_LIB.read_text(encoding="utf-8"))
ns_literals = [
    n.value for n in ast.walk(tree)
    if isinstance(n, ast.Constant) and isinstance(n.value, str) and "north-star.json" in n.value
    and "never parsing" not in n.value
]
check(ns_literals, ["sextant/north-star.json", "reports/north-star.json"],
      "portfoliolib never opens north-star.json (named only in RING0_PREFIXES)")

# Missing North Star: strategic blocked, maintenance allowed, wrapper records north-star CLI calls
wrap_log = T / "ns_calls.log"
wrap_script = T / "sextant_wrap.py"
wrap_script.write_text(
    "import pathlib, subprocess, sys\n"
    f"pathlib.Path({str(wrap_log)!r}).open('a').write(' '.join(sys.argv[1:]) + '\\n')\n"
    f"raise SystemExit(subprocess.call([sys.executable, {str(SEXTANT)!r}, *sys.argv[1:]]))\n",
    encoding="utf-8",
)
cands_ns0 = [
    mk_cand(1, outcome_class="maintenance", lens="reliability", title="Fix flaky check"),
    mk_cand(2, outcome_class="feature", lens="product", title="Strategic expansion"),
    mk_cand(3, proposed_route="propose", reversible=False, irreversible_urgent=True, title="Urgent contract"),
]
plan0 = portfoliolib.run_portfolio(
    common, wrap_script, {"candidates": cands_ns0}, cycle="2026-W45",
    now_dt=portfoliolib.parse_now("2026-11-02T02:00:00Z"),
)
calls_logged = wrap_log.read_text(encoding="utf-8").splitlines()
check(calls_logged, ["north-star check --json", "north-star show --json"],
      "portfolio invokes `sextant north-star check --json` and `show --json`")
check(plan0["north_star"]["strategic"], False, "missing North Star blocks strategic allocation")
has(plan0["north_star"]["memo_line"], "No usable North Star", "  populates one-line memo notice")
by_fid0 = {i["finding_id"]: i["route"] for i in plan0["items"]}
# Note: with 1 build and default control_slots=1, f-1 would be control-rerouted unless control_slots=0 or urgent;
# let's verify f-2 was parked for strategic block and f-3 proposed:
check(by_fid0["f-2"], "park", "  strategic candidate parked when North Star missing")
check(by_fid0["f-3"], "propose", "  urgent irreversible decision still proposed")

# CLI end-to-end: init North Star with complete goals, non_goals, and control_slots_per_week=0 for deterministic route checks
r_init = cli("north-star", "init", "--force")
check(r_init.returncode, 0, "north-star init succeeds")
ns_path = T / "cfg" / "sextant" / "north-star.json"
ns_doc = json.loads(ns_path.read_text(encoding="utf-8"))
ns_doc["goals"] = [
    {"id": "g1", "outcome": "Ship core loop", "measure": "G2 down", "horizon": "2026-Q4", "priority": 1},
    {"id": "g2", "outcome": "Grow venture", "measure": "MRR", "horizon": "2027-Q1", "priority": 2},
]
ns_doc["non_goals"] = ["dormant-area"]
ns_doc["caps"]["control_slots_per_week"] = 0
ns_doc["caps"]["builds_per_week"] = 1
ns_path.write_text(json.dumps(ns_doc, indent=2) + "\n", encoding="utf-8")

cand_file = T / "cands1.json"
out_file = T / "plan1.json"
cand_file.write_text(json.dumps({"candidates": [
    mk_cand(10, goal_ref="g2", title="Goal 2 item"),
    mk_cand(11, goal_ref="g1", title="Goal 1 item"),
    mk_cand(12, goal_ref="g1", target_scope="dormant-area", title="Non-goal item"),
]}), encoding="utf-8")
r_pf = cli("portfolio", "--candidates", str(cand_file), "--out", str(out_file),
           "--cycle", "2026-W45", "--now", "2026-11-02T02:00:00Z")
check(r_pf.returncode, 0, "sextant portfolio CLI writes --out and exits 0")
has(r_pf.stdout, "portfolio 2026-W45", "  human summary names cycle and North Star")
plan1 = json.loads(out_file.read_text(encoding="utf-8"))
check(plan1["north_star"]["strategic"], True, "complete North Star enables strategic allocation")
check([b["finding_id"] for b in plan1["routes"]["build"]], ["f-11"], "goal priority 1 beats goal priority 2 under builds cap=1")
by_fid1 = {i["finding_id"]: i for i in plan1["items"]}
check((by_fid1["f-12"]["route"], by_fid1["f-12"]["wake_when"]), ("park", "non_goal_removed"),
      "candidate in North Star non_goals is parked")
check(len(plan1["goal_tradeoffs"]), 2, "goal_tradeoffs preserves separate goals without scalar collapse")

# Corrupt North Star (exit 4): blocks unattended launches, surfaces urgent fix
ns_bak = ns_path.read_text(encoding="utf-8")
ns_path.write_text("{corrupt\n", encoding="utf-8")
cand_bad_ns = T / "cands_bad_ns.json"
cand_bad_ns.write_text(json.dumps({"candidates": [
    mk_cand(15, outcome_class="maintenance", title="Routine maint"),
    mk_cand(16, p0=True, title="Urgent P0"),
]}), encoding="utf-8")
r_bad_ns = cli("portfolio", "--candidates", str(cand_bad_ns), "--cycle", "2026-W45", "--now", "2026-11-02T02:00:00Z", "--json")
check(r_bad_ns.returncode, 0, "corrupt North Star produces explicit degraded plan without crashing")
plan_bad_ns = json.loads(r_bad_ns.stdout)
check((plan_bad_ns["north_star"]["unusable"], plan_bad_ns["g6"]), (True, "red"), "  marks North Star unusable and G6 red")
by_bad = {i["finding_id"]: i for i in plan_bad_ns["items"]}
check(by_bad["f-15"]["route"], "park", "  blocks routine unattended build under unusable North Star")
has(by_bad["f-15"]["reason"], "the next step waits for a run to end", "  unusable refusal keeps waiting words")
check(by_bad["f-16"]["route"], "propose", "  surfaces urgent P0 fix to owner under unusable North Star")

# Restore clean North Star with builds_per_week=3, soundings_per_week=2, control_slots_per_week=0
ns_doc = json.loads(ns_bak)
ns_doc["caps"]["builds_per_week"] = 3
ns_doc["caps"]["control_slots_per_week"] = 0
ns_doc["error_budgets"] = {"live-red": {"remaining": 0}, "live-green": {"remaining": 3}}
ns_path.write_text(json.dumps(ns_doc, indent=2) + "\n", encoding="utf-8")

print("Shared-cause merging & confidential isolation")
cands_merge = [
    mk_cand(20, scope="alpha", target_scope="alpha", theme_id="slow-lint", found_by="fable", est_list_usd=12.0),
    mk_cand(21, scope="beta", target_scope="alpha", theme_id="slow-lint", found_by="codex", also_found_by=["argon"], est_list_usd=12.0),
    mk_cand(22, scope="conf-1", target_scope="conf-1", privacy_class="confidential", theme_id="slow-lint", est_list_usd=8.0),
    mk_cand(23, scope="conf-1", target_scope="alpha", privacy_class="confidential", title="Cross-scope confidential"),
]
plan_m = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": cands_merge}, cycle="2026-W45",
    now_dt=portfoliolib.parse_now("2026-11-02T02:00:00Z"),
)
check(len(plan_m["merged"]), 1, "open findings sharing theme_id merge across scopes")
check(plan_m["merged"][0]["merged_finding_ids"], ["f-20", "f-21"], "  merged_finding_ids records both open findings")
by_m = {i["finding_id"]: i for i in plan_m["items"]}
check(by_m["f-20"]["forecast_list_usd"], 12.0, "  merged candidate counts forecast cost once, not twice")
check("f-22" in by_m, True, "confidential finding never merges with open scopes even on matching theme_id")
check(by_m["f-23"]["route"], "propose", "confidential finding targeting another scope routes to propose")
check(sorted(next(c for c in portfoliolib.merge_shared_causes(cands_merge)[0] if c["id"] == "f-20")["paths"]),
      ["src/mod_20.py", "src/mod_21.py"], "  the merged item carries both findings' paths")
split, _ = portfoliolib.merge_shared_causes([
    mk_cand(24, scope="alpha", theme_id="split-cause"),
    mk_cand(25, scope="beta", theme_id="split-cause", reversible=False),
    mk_cand(26, scope="gamma", theme_id="split-cause", ring0=True),
])
check(sorted(c["id"] for c in split), ["f-24", "f-25", "f-26"],
      "one cause whose findings route differently (irreversible, Ring 0) stays standalone, each judged on its own")
for flag in ({"proposed_route": "propose"}, {"live_system": True}, {"mode": "ask"}, {"physical": "ha"},
             {"autofinish_exclude": True}, {"kill_criterion_met": True}):
    sp2, _ = portfoliolib.merge_shared_causes([mk_cand(27, theme_id="flag-cause"), mk_cand(28, scope="beta", theme_id="flag-cause", **flag)])
    check(len(sp2), 2, "  a second finding carrying %s is not folded into the first one's route" % list(flag)[0])
sp3, _ = portfoliolib.merge_shared_causes([
    mk_cand(29, theme_id="desc-cause", observation="seen in alpha", source_freshness="2026-11-01", est_list_usd=5.0),
    mk_cand(30, scope="beta", theme_id="desc-cause", observation="seen in beta", source_freshness="2026-11-02",
            est_list_usd=40.0, owner_minutes=30)])
check((len(sp3), sp3[0]["est_list_usd"], sp3[0]["owner_minutes"]), (1, 40.0, 30),
      "findings differing only in the schema's descriptive fields merge, at the larger cost and minutes")
sp4, _ = portfoliolib.merge_shared_causes([mk_cand(31, theme_id="goal-cause"), mk_cand(32, scope="beta", theme_id="goal-cause", goal_ref="g1")])
check(len(sp4), 2, "  a second finding with its own goal stays standalone (the goal ranks it)")
sp5, _ = portfoliolib.merge_shared_causes([mk_cand(33, theme_id="np-cause", paths=[]), mk_cand(34, scope="beta", theme_id="np-cause")])
check(len(sp5), 2, "  a finding naming no paths never takes another's paths")
# The router reads a zero estimate as its default ($15 a build): a merge never lowers that (S6's third landing).
plan_e = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": [mk_cand(35, theme_id="est-cause", est_list_usd=0, goal_ref="g1"),
                                     mk_cand(36, scope="beta", theme_id="est-cause", est_list_usd=0.5, goal_ref="g1")]},
    cycle="2026-W45", now_dt=portfoliolib.parse_now("2026-11-02T02:00:00Z"))
by_e = {i["finding_id"]: i for i in plan_e["items"]}
check((by_e["f-35"]["route"], by_e["f-35"]["forecast_list_usd"]), ("build", 15.0),
      "  a merge with a member whose estimate reads as the default keeps the default forecast")
# A `paths` that is not a list of strings cannot be judged off Ring 0 (a bare string iterates characters).
for bad in ("modules/regatta/bin/gate", [{"path": "modules/regatta/bin/gate"}], [["modules/regatta/bin/gate"]]):
    check((portfoliolib._touches_ring0({"paths": bad}, ()), portfoliolib._touches_autofinish_exclude({"paths": bad}, ())),
          (True, True), "a `paths` of %s reads as Ring 0 and excluded" % type(bad).__name__ + (
              "" if isinstance(bad, str) else " of %s" % type(bad[0]).__name__))
sp6, _ = portfoliolib.merge_shared_causes([mk_cand(37, theme_id="bad-paths", paths="src/x.py"),
                                           mk_cand(38, scope="beta", theme_id="bad-paths", paths="src/x.py")])
check(len(sp6), 2, "  findings with an unreadable `paths` never merge")
plan_bp = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": [mk_cand(39, goal_ref="g1", paths="modules/regatta/bin/gate")]},
    cycle="2026-W45", now_dt=portfoliolib.parse_now("2026-11-02T02:00:00Z"))
check(plan_bp["items"][0]["route"], "propose", "  a bare-string `paths` routes to an owner proposal, never a build")

print("Hard constraints & 6-route predicates")
# .studio-brake
brake_f = Path(os.environ["HOME"]) / ".studio-brake"
brake_f.write_text("hold\n", encoding="utf-8")
plan_br = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": [mk_cand(30, goal_ref="g1")]}, cycle="2026-W45",
    now_dt=portfoliolib.parse_now("2026-11-02T02:00:00Z"),
)
brake_f.unlink()
check(plan_br["items"][0]["route"], "park", ".studio-brake parks starting builds")
has(plan_br["items"][0]["reason"], "the next step waits for a run to end", "  .studio-brake refusal keeps waiting words")

# Login headroom < 25%
_hr_env0 = os.environ.pop("PORTFOLIO_HEADROOM_PCT", None)
plan_hr = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": [mk_cand(31, goal_ref="g1")], "login_headroom_pct": 18.5}, cycle="2026-W45",
    now_dt=portfoliolib.parse_now("2026-11-02T02:00:00Z"),
)
check(plan_hr["items"][0]["route"], "park", "login headroom < 25% parks starting builds")
has(plan_hr["items"][0]["reason"], "the next step waits for a run to end", "  headroom refusal keeps waiting words")
_hr_env = os.environ.pop("PORTFOLIO_HEADROOM_PCT", None)
plan_hr0 = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": [mk_cand(32, goal_ref="g1")]}, cycle="2026-W45",
    now_dt=portfoliolib.parse_now("2026-11-02T03:00:00Z"),
)
check(plan_hr0["items"][0]["route"], "park", "login headroom unread: launches park (fails closed)")
has(plan_hr0["items"][0]["reason"], "login headroom unread", "  saying the headroom did not read")
os.environ["PORTFOLIO_HEADROOM_PCT"] = _hr_env or "100"

# Error budgets, Ring-0, autofinish_exclude, 1 auto-PR/repo, path overlap, burden accounting, kill vs live_venture_end, pin, strategy rung
repo_dir = T / "proj" / "monorepo"
(repo_dir / ".git").mkdir(parents=True, exist_ok=True)
(repo_dir / ".claude").mkdir(parents=True, exist_ok=True)
(repo_dir / "AGENTS.md").write_text("- live: none\n", encoding="utf-8")
(repo_dir / ".claude" / "workflow.json").write_text(json.dumps({
    "autofinish_exclude": ["modules/helm/bin/"],
    "autofinish_leaks": ["modules/wharf/bin/council"],
}), encoding="utf-8")

cands_pred = [
    mk_cand(40, goal_ref="g1", target_scope="live-red", title="Feature on red budget"),
    mk_cand(41, goal_ref="g1", target_scope="live-red", security=True, title="Security fix on red budget"),
    mk_cand(42, goal_ref="g1", repo="monorepo", paths=["modules/regatta/bin/gate"], title="Ring-0 gate edit"),
    mk_cand(43, goal_ref="g1", repo="monorepo", paths=["modules/helm/bin/board.js"], title="Exclude outside Ring 0"),
    mk_cand(44, goal_ref="g1", repo="monorepo", paths=["modules/helm/bin/engine.js"], title="Overlapping path"),
    mk_cand(45, goal_ref="g1", repo="monorepo", paths=["modules/atlas/bin/routine"], title="Disjoint path in monorepo"),
    mk_cand(46, goal_ref="g1", repo="busy-repo", title="Repo with open auto-PR"),
    mk_cand(47, goal_ref="g1", recurring_decision_class=True, retires_asks=["ask-1"], retirement_observation="asks count", title="Only 1 retired ask"),
    mk_cand(48, goal_ref="g1", recurring_decision_class=True, retires_asks=["ask-1", "ask-2"], retirement_observation="0 asks in 14d", proposed_route="pin", title="Valid burden retirement"),
    mk_cand(49, goal_ref="g1", recurring_decision_class=True, retires_asks=["ask-1", "ask-2"], retirement_observation="dup credit", proposed_route="pin", title="Duplicate ask credit"),
    mk_cand(50, kill_criterion_met=True, title="Dead experiment"),
    mk_cand(51, kill_criterion_met=True, live_venture_end=True, title="Live venture past time box"),
    mk_cand(52, goal_ref="g1", lens="strategy", proposed_route="propose", reversible=False, title="Strategy mid-month"),
]
# Run on 2026-W46 (Mon 2026-11-09, day 9 -> not first cycle of month) with higher builds cap to test all simultaneously
ns_doc["caps"]["builds_per_week"] = 5
ns_doc["caps"]["builds_usd_list_per_week"] = 100.0
ns_path.write_text(json.dumps(ns_doc, indent=2) + "\n", encoding="utf-8")

plan_p = portfoliolib.run_portfolio(
    common, SEXTANT,
    {"candidates": cands_pred, "open_auto_pr_repos": ["busy-repo"]},
    cycle="2026-W46", now_dt=portfoliolib.parse_now("2026-11-09T02:00:00Z"),
)
by_p = {i["finding_id"]: i for i in plan_p["items"]}
check(by_p["f-40"]["route"], "park", "breached 4-week error budget parks non-urgent work")
has(by_p["f-40"]["reason"], "the next step waits for a run to end", "  error-budget refusal keeps waiting words")
check(by_p["f-41"]["route"], "build", "security fix passes even when scope's error budget is breached")
check(by_p["f-42"]["route"], "propose", "Ring-0 path routes to held owner proposal, never unattended build")
check((by_p["f-43"]["route"], by_p["f-43"]["lands"]), ("build", "auto"),
      "autofinish_exclude path outside Ring 0 builds unattended and lands with the top-tier review (2026-12-05)")
# Note: modules/helm/bin/board.js vs modules/helm/bin/engine.js are sibling files (disjoint!), let's check both and test directory prefix overlap too!
check(by_p["f-45"]["route"], "build", "disjoint paths in same monorepo both build")
check(by_p["f-46"]["route"], "park", "1 open auto-PR per repo parks second PR")
has(by_p["f-46"]["reason"], "the next step waits for a run to end", "  open-auto-PR refusal keeps waiting words")
check(by_p["f-47"]["route"], "park", "burden accounting rejects recurring decision class with < 2 retired asks")
check(by_p["f-48"]["route"], "pin", "burden accounting admits recurring class naming 2 uncredited asks + observation")
check(by_p["f-49"]["route"], "park", "burden accounting never counts a retired ask credit twice")
check((by_p["f-50"]["route"], by_p["f-50"]["cooldown_days"]), ("kill", 90), "kill criterion met routes to kill with 90d cooldown")
check(by_p["f-51"]["route"], "propose", "ending a live venture is always propose, never kill")
check((by_p["f-52"]["route"], by_p["f-52"]["wake_when"]), ("park", "first_cycle_of_month"),
      "strategy lens parks outside month's first cycle")

# Strategy lens on month's first cycle (2026-W45, Mon 2026-11-02, day 2) + true overlapping path prefix + 5-decision overflow
cands_m1 = [
    mk_cand(60, goal_ref="g1", repo="monorepo", paths=["modules/atlas/bin"], title="Dir touch"),
    mk_cand(61, goal_ref="g1", repo="monorepo", paths=["modules/atlas/bin/routine"], title="File inside dir touch"),
    mk_cand(62, goal_ref="g1", lens="strategy", proposed_route="propose", reversible=False, title="Strategy first week"),
] + [
    mk_cand(70 + k, goal_ref="g2", proposed_route="propose", reversible=False, title=f"Extra decision {k}")
    for k in range(6)
]
plan_m1 = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": cands_m1}, cycle="2026-W45",
    now_dt=portfoliolib.parse_now("2026-11-02T02:00:00Z"),
)
by_m1 = {i["finding_id"]: i for i in plan_m1["items"]}
check(by_m1["f-60"]["route"], "build", "first monorepo build admitted")
check(by_m1["f-61"]["route"], "park", "overlapping path in same monorepo parked")
has(by_m1["f-61"]["reason"], "the next step waits for a run to end", "  path-overlap refusal keeps waiting words")
check(by_m1["f-62"]["route"], "propose", "strategy lens runs on month's first cycle (day 1..7)")
check(len(plan_m1["routes"]["propose"]), 5, "memo decisions capped at 5")
overflowed = [i for i in plan_m1["routes"]["park"] if i["wake_when"] == "decision_slot_free"]
check(len(overflowed), 2, "2 lower-ranked decisions overflow from propose to park")

print("Per-provider ceiling meter, S13 stand-in logs, & RESERVATION ledger")
# Clean reservations ledger for isolated meter tests
res_file = T / "plumb" / "evolve" / "reservations.jsonl"
if res_file.exists():
    res_file.unlink()

# 1) Before S13 (no rates.json): codex & gemini are unknown (g6=red); only claude starts
cands_s13_pre = [
    mk_cand(80, goal_ref="g1", provider="claude", est_list_usd=15.0, title="Claude build"),
    mk_cand(81, goal_ref="g1", provider="codex", arm="challenger-codex", est_list_usd=5.0, title="Codex build"),
    mk_cand(82, goal_ref="g1", provider="gemini", arm="challenger-gemini", est_list_usd=5.0, title="Gemini build"),
]
plan_pre = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": cands_s13_pre}, cycle="2026-W45",
    now_dt=portfoliolib.parse_now("2026-11-03T02:00:00Z"),
)
check((plan_pre["providers"]["claude"]["status"], plan_pre["providers"]["codex"]["status"],
       plan_pre["providers"]["gemini"]["status"], plan_pre["g6"]),
      ("ok", "unknown", "unknown", "red"),
      "before S13 (no rates.json): claude ok, codex & gemini unknown, G6 red")
by_pre = {i["finding_id"]: i for i in plan_pre["items"]}
check((by_pre["f-80"]["route"], by_pre["f-81"]["route"], by_pre["f-82"]["route"]),
      ("build", "park", "park"),
      "  only Claude arm starts; Codex and Gemini wait")
has(by_pre["f-81"]["reason"], "the next step waits for a run to end", "  unknown-provider refusal keeps waiting words")

# 2) Claude cross-host usage-report CSVs + missing loop-host detection
usage_dir = T / "usage"
runs_rec_dir = T / "evolve-runs"
(usage_dir / "yard-a" / "calls").mkdir(parents=True, exist_ok=True)
(usage_dir / "yard-b" / "calls").mkdir(parents=True, exist_ok=True)
runs_rec_dir.mkdir(parents=True, exist_ok=True)
os.environ["USAGE_DATA"] = str(usage_dir)
os.environ["EVOLVE_RUN_RECORDS"] = str(runs_rec_dir)

# yard-a ran non-loop ($400) + loop evolve-0000000000000050 ($80 on regatta); yard-b ran weekly-run:sextant ($20)
usage_csv(usage_dir / "yard-a" / "calls" / "2026-11-02.csv", [
    ("2026-11-02", "claude/yard-a/feature-x", "code", "work", "/p/venture", "400.00"),
    ("2026-11-02", "claude/yard-a/evolve-0000000000000050", "code", "evolve build", "/p/regatta", "80.00"),
    # the loop's own build branch (an Evolve step), not the loop's spend: fleet, not loop
    ("2026-11-02", "claude/yard-a/2026-11-02-evolve-s6-portfolio", "", "S6 build", "/p/regatta", "0.00"),
])
usage_csv(usage_dir / "yard-b" / "calls" / "2026-11-03.csv", [
    ("2026-11-03", "main", "sextant", "weekly", "/p/regatta", "20.00"),
])
# Record that yard-c ran a Claude loop session on 2026-11-03, with NO yard-c CSV yet -> claude must read unknown!
(runs_rec_dir / "run-c.json").write_text(json.dumps({
    "host": "yard-c", "provider": "claude", "date": "2026-11-03",
}), encoding="utf-8")

plan_gap = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": [mk_cand(83, goal_ref="g1", provider="claude", est_list_usd=10.0)]},
    cycle="2026-W45", now_dt=portfoliolib.parse_now("2026-11-03T12:00:00Z"),
)
check(plan_gap["providers"]["claude"]["status"], "unknown",
      "missing usage-report CSV from host that ran loop work marks Claude week unknown")
check(plan_gap["items"][0]["route"], "park", "  and blocks new Claude launches")

# Now yard-c pushes its CSV ($10 loop spend); yard-quiet has NO loop runs and no CSV -> Claude ok!
(usage_dir / "yard-c" / "calls").mkdir(parents=True, exist_ok=True)
usage_csv(usage_dir / "yard-c" / "calls" / "2026-11-03.csv", [
    ("2026-11-03", "main", "aurora", "aurora pass", "/p/regatta", "10.00"),
])

# 3) Write S13 stand-in rates.json (including Gemini Argon 2026-11-30 vs 2026-12-01 rate step!)
rates_file = T / "plumb" / "evolve" / "rates.json"
rates_file.parent.mkdir(parents=True, exist_ok=True)
rates_file.write_text(json.dumps({
    "defaults": {"codex": "gpt-6-astra", "gemini": "gemini-4-argon"},
    "models": {
        "gpt-6-astra": [
            {"since": "2026-01-01", "input_mtok": 10.0, "cached_input_mtok": 1.0, "output_mtok": 50.0,
             "source": "stand-in S13 codex rate"}
        ],
        "gemini-4-argon": [
            {"since": "2026-01-01", "until": "2026-11-30", "input_mtok": 2.0, "cached_input_mtok": 0.10, "output_mtok": 10.0,
             "source": "stand-in S13 argon intro rate"},
            {"since": "2026-12-01", "input_mtok": 4.0, "cached_input_mtok": 0.20, "output_mtok": 20.0,
             "source": "stand-in S13 argon post-dec1 rate"},
        ],
        "gemini-4-neon": [
            {"since": "2026-11-18", "input_mtok": 3.0, "cached_input_mtok": 0.15, "output_mtok": 15.0,
             "source": "stand-in google-models Neon rate, no step"},
        ],
    },
}, indent=2) + "\n", encoding="utf-8")

# Before harness-runs or agy-usage.jsonl exist, with rates.json present -> 0.0 spend, G6 green!
if res_file.exists():
    res_file.unlink()
plan_zero = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": []}, cycle="2026-W45",
    now_dt=portfoliolib.parse_now("2026-11-03T12:00:00Z"),
)
check((plan_zero["providers"]["claude"]["spent_list_usd"],
       plan_zero["providers"]["codex"]["spent_list_usd"],
       plan_zero["providers"]["gemini"]["spent_list_usd"],
       plan_zero["g6"]),
      (110.0, 0.0, 0.0, "green"),
      "Claude filters loop-only CSV rows ($110 vs $510 fleet), absent Codex/Gemini logs read $0 with rates.json, G6 green")
check(plan_zero["framework_share"]["fleet_list_usd"], 510.0, "  framework_share denominator uses full fleet Claude spend ($510)")
check(plan_zero["framework_share"]["framework_list_usd"], 110.0, "  framework_share numerator counts regatta/overlay/loop spend ($110)")


class TwoRepos:
    """The core's two reads _framework_names makes: the overlay's marker and atlas's key of the layer."""
    overlay_root = staticmethod(lambda: Path("/p/the-overlay"))
    config_lines = staticmethod(lambda key: ["the-layer", "/p/elsewhere"] if key == "atlas/layer" else None)


check(portfoliolib._framework_names(TwoRepos), {"regatta", "the-overlay", "the-layer"},
      "  the overlay and the layer in two repos: both count as the framework, the layer by its key's name")

# Stand-in Codex harness record ($36 list) and Gemini agy-usage.jsonl ($7.20 in Nov, $14.40 in Dec!)
M = 10**6
harness_dir = T / "logs" / "harness-runs"
harness_dir.mkdir(parents=True, exist_ok=True)
(harness_dir / "codex-1.json").write_text(json.dumps({
    "id": "codex-1",
    "name": "evolve-challenger",
    "branch": "claude/yard-a/evolve-0000000000000055",
    "started_at": "2026-11-03T01:00:00Z",
    "model": "gpt-6-astra",
    "cost": {"input_tokens": 2 * M, "cached_input_tokens": 1 * M, "output_tokens": 500000},
}), encoding="utf-8")
# Non-loop codex run should be ignored by loop ceiling
(harness_dir / "codex-other.json").write_text(json.dumps({
    "id": "codex-other",
    "name": "manual-bench",
    "branch": "claude/yard-a/manual-bench",
    "started_at": "2026-11-03T01:00:00Z",
    "cost": {"input_tokens": 9 * M, "cached_input_tokens": 0, "output_tokens": 1 * M},
}), encoding="utf-8")

# The meta rotation's turn as harness writes it (S13): its own name, a packet repo's branch, `started` in epoch seconds.
meta_rec = harness_dir / "codex-meta.json"
meta_rec.write_text(json.dumps({
    "run": "codex-run-m", "name": "evolve-meta-slice-1", "branch": "claude/evolve-meta-2026-11-08", "model": "gpt-6-astra",
    "started": datetime.datetime(2026, 11, 8, 12).timestamp(),
    "cost": {"input_tokens": 1 * M, "cached_input_tokens": 1 * M, "output_tokens": 0, "usd": None},
}), encoding="utf-8")
_mr, _me = portfoliolib.load_rates_table(common)
_mon, _sun = portfoliolib.cycle_bounds("2026-W45")
_with = portfoliolib.read_codex_week(common, _mr, _mon, _sun)
_rec = json.loads(meta_rec.read_text(encoding="utf-8"))
meta_rec.write_text(json.dumps(dict(_rec, name="evolve-meta-fixes", branch="claude/h/2026-11-08-evolve-meta-fixes")), encoding="utf-8")
_build = portfoliolib.read_codex_week(common, _mr, _mon, _sun)
meta_rec.unlink()
_without = portfoliolib.read_codex_week(common, _mr, _mon, _sun)
check(_build, _without, "a build of a branch named after the rotation is not the loop's spend")
check((_with["status"], _with["spent_list_usd"] > _without["spent_list_usd"]), ("ok", True),
      "a meta rotation turn is the loop's Codex spend, dated by harness's own `started`")

agy_log = T / "plumb" / "evolve" / "agy-usage.jsonl"
agy_log.write_text(
    json.dumps({
        "id": "agy-1", "date": "2026-11-03", "model": "gemini-4-argon",
        "usage": {"input_tokens": 1 * M, "cached_input_tokens": 2 * M, "output_tokens": 500000},
    }) + "\n" +
    json.dumps({
        "id": "agy-dec", "date": "2026-12-01", "model": "gemini-4-argon",
        "usage": {"input_tokens": 1 * M, "cached_input_tokens": 2 * M, "output_tokens": 500000},
    }) + "\n",
    encoding="utf-8",
)

cands_meter = [
    mk_cand(90, goal_ref="g1", provider="codex", est_list_usd=20.0, paths=["src/c1.py"], title="Codex fits ($36+$20 <= $150)"),
    mk_cand(91, goal_ref="g1", provider="codex", est_list_usd=100.0, paths=["src/c2.py"], title="Codex exceeds ($56+$100 > $150)"),
    mk_cand(92, goal_ref="g1", provider="gemini", proposed_route="sound", est_list_usd=12.0, title="Gemini sounding"),
]
plan_mt = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": cands_meter}, cycle="2026-W45",
    now_dt=portfoliolib.parse_now("2026-11-03T15:00:00Z"),
)
check(plan_mt["providers"]["codex"]["spent_list_usd"], 36.0, "Codex cached-inside-input tokens priced at $36.00 list (non-loop ignored)")
check(plan_mt["providers"]["gemini"]["spent_list_usd"], 7.2, "Gemini Nov 3 tokens priced at intro rate ($7.20 list)")
by_mt = {i["finding_id"]: i for i in plan_mt["items"]}
check((by_mt["f-90"]["route"], by_mt["f-91"]["route"], by_mt["f-92"]["route"]),
      ("build", "park", "sound"),
      "Codex within ceiling builds, Codex over ceiling parks, Gemini sounding admitted")
has(by_mt["f-91"]["reason"], "the next step waits for a run to end", "  ceiling refusal keeps waiting words")

# Check Dec 1 rate doubling (2026-W49 covers 2026-11-30..2026-12-06)
plan_dec = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": []}, cycle="2026-W49",
    now_dt=portfoliolib.parse_now("2026-12-02T02:00:00Z"),
)
check(plan_dec["providers"]["gemini"]["spent_list_usd"], 14.4, "Gemini Dec 1 tokens automatically price at 2x post-intro rate ($14.40)")
# A record with no model reads the code's default, Neon (Antigravity's own), where the table names no default
neon_only = {"models": json.loads(rates_file.read_text(encoding="utf-8"))["models"]}
check(portfoliolib.price_tokens(neon_only, "gemini", None, "2026-11-24", 1 * M, 0, 1 * M, False), (18.0, None),
      "no model and no table default: Gemini tokens price at Neon's row ($3 in, $15 out per 1M)")
check(portfoliolib.price_tokens(neon_only, "gemini", None, "2026-11-17", 1 * M, 0, 1 * M, False)[1],
      "no rate row for 'gemini-4-neon' covering 2026-11-17", "  a day before Neon's first row prices nothing")

# Validate reservations.jsonl against evolve_schema and test held -> reconciled transition!
res_lines = [json.loads(l) for l in res_file.read_text(encoding="utf-8").splitlines() if l.strip()]
if HAS_SCHEMA:
    probs = [p for r in res_lines for p in evolve_schema.validate("reservation", r)]
    check(probs, [], "every row in reservations.jsonl matches evolve's RESERVATION schema")

aid_90 = f"{90:016x}"
check(any(r["action_id"] == aid_90 and r["state"] == "held" and r["actual_usd"] is None for r in res_lines),
      True, "admitted Codex build writes held RESERVATION row")

# Now actual token record for aid_90 lands in harness-runs; next portfolio evaluation reconciles it!
(harness_dir / "codex-90.json").write_text(json.dumps({
    "id": "codex-90",
    "action_id": aid_90,
    "name": f"evolve-{aid_90}",
    "started_at": "2026-11-04T01:00:00Z",
    "model": "gpt-6-astra",
    "cost": {"input_tokens": 1 * M, "cached_input_tokens": 0, "output_tokens": 100000},
}), encoding="utf-8")
_before = res_file.read_bytes()
_read = portfoliolib.evaluate_providers(common, portfoliolib.read_north_star_via_verb(SEXTANT), "2026-W45",
                                        "2026-11-04T02:00:00Z", record=False)[0]
check((_read["codex"]["status"], res_file.read_bytes() == _before), ("ok", True),
      "a meter read with record=False reconciles in its answer and writes nothing")
plan_rec = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": []}, cycle="2026-W45",
    now_dt=portfoliolib.parse_now("2026-11-04T02:00:00Z"),
)
res_after = [json.loads(l) for l in res_file.read_text(encoding="utf-8").splitlines() if l.strip()]
latest_90 = [r for r in res_after if r["action_id"] == aid_90][-1]
check((latest_90["state"], latest_90["actual_usd"]), ("reconciled", 15.0),
      "held RESERVATION reconciles to actual_usd ($15.00) once run tokens appear")

# Torn agy-usage.jsonl marks Gemini unknown without breaking Claude or Codex
agy_log.write_text("{torn-json\n", encoding="utf-8")
plan_torn = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": [mk_cand(95, goal_ref="g1", provider="gemini", est_list_usd=5.0)]},
    cycle="2026-W45", now_dt=portfoliolib.parse_now("2026-11-04T03:00:00Z"),
)
check((plan_torn["providers"]["gemini"]["status"], plan_torn["providers"]["codex"]["status"], plan_torn["items"][0]["route"]),
      ("unknown", "ok", "park"),
      "torn Gemini log marks Gemini unknown and parks Gemini launch while Codex stays ok")

print("Counterfactual control slot & displacement")
agy_log.unlink()
ns_doc["caps"]["control_slots_per_week"] = 1
ns_doc["caps"]["builds_per_week"] = 3
ns_path.write_text(json.dumps(ns_doc, indent=2) + "\n", encoding="utf-8")
cands_ctrl = [
    mk_cand(100, goal_ref="g1", p0=True, paths=["src/p0.py"], title="Urgent P0 fix"),
    mk_cand(101, goal_ref="g1", paths=["src/r1.py"], title="Reversible build A"),
    mk_cand(102, goal_ref="g1", paths=["src/r2.py"], title="Reversible build B"),
    mk_cand(103, goal_ref="g2", requires_min_n=True, evidence_refs=[{"source": "x", "path": "y", "count": 2}], title="Waiting low-n item"),
]
plan_c1 = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": cands_ctrl}, cycle="2026-W45",
    now_dt=portfoliolib.parse_now("2026-11-04T04:00:00Z"),
)
plan_c2 = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": cands_ctrl}, cycle="2026-W45",
    now_dt=portfoliolib.parse_now("2026-11-04T05:00:00Z"),
)
check(plan_c1["control_slot"] is not None, True, "one eligible reversible build rerouted as counterfactual control slot")
check(plan_c1["control_slot"]["finding_id"] in ("f-101", "f-102"), True, "  P0 fix is never chosen as the control slot")
check(plan_c1["control_slot"]["action_id"], plan_c2["control_slot"]["action_id"], "  control slot pick is deterministic within a cycle")
ctrl_item = [i for i in plan_c1["routes"]["propose"] if i["control_slot"]][0]
check(ctrl_item["route"], "propose", "  control slot sits in routes.propose")
check(len(plan_c1["routes"]["build"]), 2, "  remaining two builds stay in routes.build")
has(plan_c1["routes"]["build"][0]["displaces"], "f-103: Waiting low-n item", "committed item names the parked work it displaces")

print("The landing review's fixes")
# Dot-prefixed Ring-0 and exclude paths keep their dot (lstrip("./") ate it).
check(portfoliolib.norm_path("./.helloworld/allowlist.txt"), ".helloworld/allowlist.txt", "norm_path drops ./ and keeps a leading dot")
check(portfoliolib._touches_ring0({"paths": [".helloworld/allowlist.txt"]}, ()), True, "a .helloworld/ path is Ring 0")
check(portfoliolib._touches_ring0({"paths": ["./.claude/workflow.json"]}, ()), True, "  and so is ./.claude/workflow.json")
check(portfoliolib._touches_ring0({"paths": ["modules/sextant/lib/portfoliolib.py"]}, ()), True,
      "  the portfolio predicates are Ring 0 themselves")
check([portfoliolib._touches_ring0({"paths": [p]}, ()) for p in ("sextant/north-star.json", "reports/north-star.json", "reports/x.json")],
      [True, True, False], "  the North Star is Ring 0 by the config dir's name and the vault's, no other report")
check(portfoliolib._touches_autofinish_exclude({"paths": [".helloworld/x"]}, (".helloworld/",)), True,
      "a dot-prefixed exclude prefix matches")
# A path that names a folder holding Ring 0, the whole repo, or leaves it cannot be shown clear (round 2).
for wide in ("modules/", "modules/regatta/hooks", ".", "", "/modules/helloworld/bin/helloworld",
             "modules/x/../../.helloworld/allowlist.txt", "Modules/Regatta/Bin/gate",
             "modules/regatta/.", "modules/regatta/hooks/.", "modules/regatta/./hooks/fence.py",
             "modules//helloworld/bin/helloworld", "*", "modules/*", "modules/sextant/lib/*.py",
             "~acct-a/modules/regatta/bin/gate", "./"):
    check(portfoliolib._touches_ring0({"paths": [wide]}, ()), True, "a path of %r reads as Ring 0" % wide)
check(portfoliolib._touches_autofinish_exclude({"paths": ["modules/wharf"]}, ("modules/wharf/hooks/",)), True,
      "  a folder holding an exclude prefix reads as excluded")
check((portfoliolib._touches_ring0({"paths": ["src/mod_1.py", "modules/sextant/README.md"]}, ()),
       portfoliolib._touches_autofinish_exclude({"paths": ["modules/wharf/bin/x"]}, ("modules/wharf/hooks/",))),
      (False, False), "  a sibling of a Ring 0 or exclude path stays clear")
plan_w = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": [mk_cand(91, goal_ref="g1", paths=["modules/"])]},
    cycle="2026-W45", now_dt=portfoliolib.parse_now("2026-11-02T02:00:00Z"))
check(plan_w["items"][0]["route"], "propose", "  a finding naming `modules/` routes to an owner proposal, never a build")
# The loop's spend is its evolve-<action_id> branches, not Evolve's own build branches.
check(portfoliolib._is_loop_claude_row({"branch": "claude/yard-a/2026-11-02-evolve-s6-portfolio"}), False,
      "an Evolve build branch is not the loop's spend")
check(portfoliolib._is_loop_claude_row({"branch": "claude/yard-a/2026-11-09-evolve-00000000000000ab"}), True,
      "  a seeded evolve-<action_id> branch is")
# An unread Claude meter is unknown, never $0.
_ud = os.environ.get("USAGE_DATA")
os.environ["USAGE_DATA"] = str(T / "no-such-usage")
mon_, sun_ = portfoliolib.cycle_bounds("2026-W45")
check(portfoliolib.read_claude_week(common, mon_, sun_)["status"], "unknown", "a missing usage-report folder reads unknown")
(T / "empty-usage").mkdir(exist_ok=True)
os.environ["USAGE_DATA"] = str(T / "empty-usage")
check(portfoliolib.read_claude_week(common, mon_, sun_)["status"], "unknown", "  so does one with no host's calls/ folder")
(T / "real-usage" / "yard-r" / "calls").mkdir(parents=True, exist_ok=True)
usage_csv(T / "real-usage" / "yard-r" / "calls" / "2026-11-02.csv", [
    ("2026-11-02", "claude/yard-r/2026-11-02-evolve-00000000000000cd", "", "loop build", "/p/regatta", "12.50"),
])
os.environ["USAGE_DATA"] = str(T / "real-usage")
_rrec = os.environ.pop("EVOLVE_RUN_RECORDS", None)  # no other host's loop runs in this case
_rr = portfoliolib.read_claude_week(common, mon_, sun_)
if _rrec is not None:
    os.environ["EVOLVE_RUN_RECORDS"] = _rrec
check((_rr["status"], _rr.get("spent_list_usd")), ("ok", 12.5), "a CSV with usage-report's own header reads ok with the right sum")
if _ud is None:
    os.environ.pop("USAGE_DATA", None)
else:
    os.environ["USAGE_DATA"] = _ud
# Eligibility fails closed: no paths, an unresolved repo, a torn workflow.json.
check(portfoliolib._repo_policy(common, {"target_scope": "no-such-scope"})[0], False,
      "a repo that does not resolve is not buildable")
check(portfoliolib._repo_policy(common, {"target_scope": "no-such-scope", "physical": "none"})[0], False,
      "  a candidate's retired `physical` key no longer stands in for a resolving repo")
_ha = T / "proj" / "harepo"
(_ha / ".git").mkdir(parents=True, exist_ok=True)
(_ha / "AGENTS.md").write_text("- physical: ha\n", encoding="utf-8")
check(portfoliolib._repo_policy(common, {"repo": "harepo"})[0], True,
      "a resolving repo whose contract keeps the retired `physical:` line is judged as any other")
torn = T / "proj" / "tornrepo"
(torn / ".claude").mkdir(parents=True, exist_ok=True)
(torn / ".claude" / "workflow.json").write_text("{torn", encoding="utf-8")
_pol = portfoliolib._repo_policy(common, {"repo": "tornrepo"})
check((_pol[0], portfoliolib._touches_autofinish_exclude({"paths": ["any/file.py"]}, _pol[1])), (True, True),
      "a torn workflow.json lands every path held")
ns_doc["caps"]["control_slots_per_week"] = 0
ns_doc["caps"]["builds_per_week"] = 1
ns_doc["caps"]["builds_usd_list_per_week"] = 100.0
ns_path.write_text(json.dumps(ns_doc, indent=2) + "\n", encoding="utf-8")
plan_np = portfoliolib.run_portfolio(
    common, SEXTANT, {"candidates": [mk_cand(110, goal_ref="g1", paths=[])]}, cycle="2026-W47",
    now_dt=portfoliolib.parse_now("2026-11-16T03:00:00Z"),
)
check(plan_np["items"][0]["route"], "propose", "a build naming no paths is proposed, never built (Ring 0 cannot be ruled out)")
# A same-cycle re-run counts an action's held reservation once, and releases what it no longer starts.
if res_file.exists():
    res_file.unlink()
cands_rr = [mk_cand(120, goal_ref="g1", paths=["src/a.py"], est_list_usd=15.0),
            mk_cand(121, goal_ref="g1", paths=["src/b.py"], est_list_usd=15.0)]
rr1 = portfoliolib.run_portfolio(common, SEXTANT, {"candidates": cands_rr}, cycle="2026-W47",
                                 now_dt=portfoliolib.parse_now("2026-11-16T03:00:00Z"))
rr2 = portfoliolib.run_portfolio(common, SEXTANT, {"candidates": cands_rr}, cycle="2026-W47",
                                 now_dt=portfoliolib.parse_now("2026-11-16T04:00:00Z"))
check(rr1["providers"]["claude"]["held_list_usd"], rr2["providers"]["claude"]["held_list_usd"],
      "a same-cycle re-run holds the same as the first run (no double count)")
check([i["route"] for i in rr2["routes"]["build"]], ["build"], "  and still builds the same one item")
rows_rr = [json.loads(x) for x in res_file.read_text(encoding="utf-8").splitlines() if x.strip()]
ns_doc["caps"]["builds_per_week"] = 0
ns_path.write_text(json.dumps(ns_doc, indent=2) + "\n", encoding="utf-8")
rr3 = portfoliolib.run_portfolio(common, SEXTANT, {"candidates": cands_rr}, cycle="2026-W47",
                                 now_dt=portfoliolib.parse_now("2026-11-16T05:00:00Z"))
rows_rr3 = [json.loads(x) for x in res_file.read_text(encoding="utf-8").splitlines() if x.strip()]
check(sorted({r["state"] for r in rows_rr3[len(rows_rr):]}), ["released"],
      "  a re-run that no longer builds an item releases its held row")
# Burden credit is kept only for a candidate whose route starts something.
ret_p = T / "plumb" / "evolve" / "retired-asks.json"
if ret_p.exists():
    ret_p.unlink()
rb = portfoliolib.run_portfolio(common, SEXTANT, {"candidates": [
    mk_cand(130, goal_ref="g1", recurring_decision_class=True, retires_asks=["ask-x", "ask-y"],
            retirement_observation="0 asks in 14d", paths=["src/c.py"])]},
    cycle="2026-W47", now_dt=portfoliolib.parse_now("2026-11-16T06:00:00Z"))
check((rb["items"][0]["route"], ret_p.exists()), ("park", False),
      "a candidate parked by the builds cap keeps no ask credit")
rb2 = portfoliolib.run_portfolio(common, SEXTANT, {"candidates": [
    mk_cand(130, goal_ref="g1", recurring_decision_class=True, retires_asks=["ask-x", "ask-y"],
            retirement_observation="0 asks in 14d", paths=["src/c.py"])]},
    cycle="2026-W47", now_dt=portfoliolib.parse_now("2026-11-16T07:00:00Z"))
check("burden accounting" in rb2["items"][0]["reason"], False, "  so a later pass does not park it for burden accounting")
ns_doc["caps"]["builds_per_week"] = 3
ns_path.write_text(json.dumps(ns_doc, indent=2) + "\n", encoding="utf-8")
cand_b = mk_cand(131, goal_ref="g1", recurring_decision_class=True, retires_asks=["ask-p", "ask-q"],
                 retirement_observation="0 asks in 14d", paths=["src/d.py"])
rb3 = portfoliolib.run_portfolio(common, SEXTANT, {"candidates": [cand_b]}, cycle="2026-W48",
                                 now_dt=portfoliolib.parse_now("2026-11-23T03:00:00Z"))
rb4 = portfoliolib.run_portfolio(common, SEXTANT, {"candidates": [cand_b]}, cycle="2026-W48",
                                 now_dt=portfoliolib.parse_now("2026-11-23T04:00:00Z"))
check((rb3["items"][0]["route"], rb4["items"][0]["route"]), ("build", "build"),
      "a same-cycle re-run of the candidate holding an ask credit still builds (credits keyed by action)")
rb5 = portfoliolib.run_portfolio(common, SEXTANT, {"candidates": [
    mk_cand(132, goal_ref="g1", recurring_decision_class=True, retires_asks=["ask-p", "ask-q"],
            retirement_observation="0 asks in 14d", paths=["src/e.py"])]},
    cycle="2026-W48", now_dt=portfoliolib.parse_now("2026-11-23T05:00:00Z"))
check(rb5["items"][0]["route"], "park", "  while another action citing the same asks is refused")
ns_doc["caps"]["builds_per_week"] = 0
ns_path.write_text(json.dumps(ns_doc, indent=2) + "\n", encoding="utf-8")
portfoliolib.run_portfolio(common, SEXTANT, {"candidates": [cand_b]}, cycle="2026-W48",
                           now_dt=portfoliolib.parse_now("2026-11-23T05:30:00Z"))
ns_doc["caps"]["builds_per_week"] = 3
ns_path.write_text(json.dumps(ns_doc, indent=2) + "\n", encoding="utf-8")
rb6 = portfoliolib.run_portfolio(common, SEXTANT, {"candidates": [
    mk_cand(133, goal_ref="g1", recurring_decision_class=True, retires_asks=["ask-p", "ask-q"],
            retirement_observation="0 asks in 14d", paths=["src/f.py"])]},
    cycle="2026-W49", now_dt=portfoliolib.parse_now("2026-11-30T03:00:00Z"))
check(rb6["items"][0]["route"], "build",
      "  a re-run that parks the credit holder gives its asks back, so the next cycle may credit them")
# The control slot is picked only while the 5-decision memo has room.
ns_doc["caps"]["control_slots_per_week"] = 1
ns_path.write_text(json.dumps(ns_doc, indent=2) + "\n", encoding="utf-8")
cands_cs = [mk_cand(200 + k, goal_ref="g1", reversible=False, paths=[f"src/p{k}.py"]) for k in range(6)] + [
    mk_cand(210, goal_ref="g1", paths=["src/cs.py"])]
pcs = portfoliolib.run_portfolio(common, SEXTANT, {"candidates": cands_cs}, cycle="2026-W48",
                                 now_dt=portfoliolib.parse_now("2026-11-23T06:00:00Z"))
by_cs = {i["finding_id"]: i for i in pcs["items"]}
check((pcs["control_slot"], by_cs["f-210"]["route"]), (None, "build"),
      "with the memo full, no control slot is taken and the build stays a build")
cands_cc = [mk_cand(220, goal_ref="g1", recurring_decision_class=True, retires_asks=["ask-c1", "ask-c2"],
                    retirement_observation="0 asks in 14d", paths=["src/cc1.py"]),
            mk_cand(221, goal_ref="g1", recurring_decision_class=True, retires_asks=["ask-c1", "ask-c2"],
                    retirement_observation="0 asks in 14d", paths=["src/cc2.py"])]
pcc = portfoliolib.run_portfolio(common, SEXTANT, {"candidates": cands_cc}, cycle="2026-W50",
                                 now_dt=portfoliolib.parse_now("2026-12-07T03:00:00Z"))
by_cc = {i["finding_id"]: i["route"] for i in pcc["items"]}
check((by_cc["f-220"], pcc["control_slot"]), ("build", None),
      "the control slot never takes a build whose ask claim parked another candidate")
ns_doc["caps"]["control_slots_per_week"] = 0
ns_path.write_text(json.dumps(ns_doc, indent=2) + "\n", encoding="utf-8")
# A credit ledger that does not read: every ask counts as credited, and the file is never saved over.
for torn in ('{"credits": {"ask-a": ', '{"credits": ["ask-a", "ask-b"]}'):
    ret_p.parent.mkdir(parents=True, exist_ok=True)
    ret_p.write_text(torn, encoding="utf-8")
    rt = portfoliolib.run_portfolio(common, SEXTANT, {"candidates": [
        mk_cand(140, goal_ref="g1", recurring_decision_class=True, retires_asks=["ask-m", "ask-n"],
                retirement_observation="0 asks in 14d", paths=["src/t.py"])]},
        cycle="2026-W51", now_dt=portfoliolib.parse_now("2026-12-14T03:00:00Z"))
    check((rt["items"][0]["route"], "does not read" in rt["items"][0]["reason"], ret_p.read_text(encoding="utf-8")),
          ("park", True, torn), "a torn or wrong-shape credit ledger parks a burden-class candidate and is kept: %r" % torn[:14])
ret_p.unlink()
# A torn workflow.json reads every path as a leak path, so nothing builds unattended on it.
tw = T / "proj" / "tornwf"
(tw / ".claude").mkdir(parents=True, exist_ok=True)
(tw / ".claude" / "workflow.json").write_text("{", encoding="utf-8")
_, _, leak_tw = portfoliolib._repo_policy(common, {"repo": str(tw)})
check((leak_tw, portfoliolib._touches_ring0({"paths": ["src/x.py"]}, leak_tw)), (("",), True),
      "a torn workflow.json reads every path as a leak path (Ring 0: proposed, never built)")

print()
if fails == 0:
    print("all passed")
    sys.exit(0)
print(f"{fails} failed")
sys.exit(1)
PY
