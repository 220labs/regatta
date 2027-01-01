#!/usr/bin/env bash
# evolve reconcile (Evolve S6): single-read registry, receipt verification (open, quiet manifest,
# confidential via scope-pass receipt + neutral scope_marker), Monday deadline & incomplete view,
# late arrival revision, pre-seed action_id persistence & crash recovery, cooldowns, and rule-only
# fallback without sextant. Scratch dirs only; no network, no model, any OS.
#   bash modules/aurora/tests/evolve-reconcile.sh
set -u
D="$(cd "$(dirname "$0")/.." && pwd -P)"
R="$(cd "$D/../.." && pwd -P)"
T="$(mktemp -d)"; T="$(cd "$T" && pwd -P)"
trap 'rm -rf "$T"' EXIT

export HOME="$T/h"
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED WEEKLY_RUN NORTH_STAR
unset EVOLVE_NOW EVOLVE_STARTS EVOLVE_SEXTANT EVOLVE_SCOPE_PASS EVOLVE_BARRIER_FILE
unset EVOLVE_ACTIVE_SHIPS_JSON EVOLVE_QUEUE_JSON EVOLVE_OPEN_PRS_JSON EVOLVE_RUN_RECORDS
unset HARNESS_RUNS_DIR USAGE_DATA PLUMB_STATE SOUNDINGS_QUEUE SOUNDINGS_STARTS

mkdir -p "$HOME" "$T/cfg/regatta" "$T/cfg/sextant" "$T/logs/fixhost/calls" "$T/proj" "$T/plumb"  # an empty usage-report host: an unread meter reads unknown
git config --global user.name t
git config --global user.email t@example.invalid
git config --global init.defaultBranch main

printf '%s\n' "$T/logs" > "$T/cfg/regatta/log-dir"
printf '%s\n' "$T/proj" > "$T/cfg/regatta/projects"
export REGATTA_CONFIG="$T/cfg" PLUMB_STATE="$T/plumb" COST_RATIO="$T/ratio.json"
# Headroom is the plan's input; unread, sextant portfolio parks every launch (fails closed).
export PORTFOLIO_HEADROOM_PCT=100
printf '{"providers": {"anthropic": {"ratio": 0.02, "week_ending": "2026-11-01"}, "codex": {"ratio": 0.075, "week_ending": "2026-11-01"}, "agy-gemini": {"ratio": 0.05, "week_ending": "2026-11-01"}}}\n' > "$T/ratio.json"

python3 - "$D" "$R" "$T" <<'PY'
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

D = Path(sys.argv[1])
R = Path(sys.argv[2])
T = Path(sys.argv[3])
EVOLVE = D / "bin" / "evolve"
SEXTANT = R / "modules" / "sextant" / "bin" / "sextant"

sys.path.insert(0, str(D / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, find_core.hooks())
import common  # noqa: E402
import evolve_schema as schema  # noqa: E402

fails = 0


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


def hasnt(haystack, needle, label):
    global fails
    if needle in str(haystack):
        print(f"  FAIL {label}: unexpectedly found [{needle!r}] in [{haystack!r}]")
        fails += 1
    else:
        print(f"  ok   {label}")


def run_evolve(*args, env_extra=None, bin_path=None):
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    return subprocess.run([sys.executable, str(bin_path or EVOLVE), *args], capture_output=True, text=True, env=env)


def mk_git_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(path), "init", "-q", "-b", "main"], check=True)
    (path / "AGENTS.md").write_text("- physical: ha\n", encoding="utf-8")  # the retired line: read as nothing
    subprocess.run(["git", "-C", str(path), "add", "AGENTS.md"], check=True)
    subprocess.run(["git", "-C", str(path), "commit", "-qm", "init"], check=True)


def mk_finding(fid, scope, cycle="2026-W45", date="2026-11-01", action_version=1, target_scope=None, **kw):
    tscope = target_scope or scope
    aid = schema.action_id(fid, action_version, tscope)
    f = {
        "id": fid,
        "theme_id": kw.pop("theme_id", None),
        "scope": scope,
        "cycle": cycle,
        "date": date,
        "need": f"Need for {fid}",
        "title": f"Title {fid}",
        "process_revision": "rev-1",
        "kind": "gap",
        "level": "EN",
        "lens": "reliability",
        "goal_ref": "g1",
        "evidence_refs": [{"source": "commits", "count": 6, "path": "x"}],
        "source_freshness": {"git": "observed"},
        "observation": "observed issue",
        "hypothesis": "fixing helps",
        "counterevidence": None,
        "p_success": 0.8,
        "intervention": "patch module",
        "alternatives": ["wait"],
        "smallest_test": "unit case",
        "capitalize_as": None,
        "acceptance_check": "bash tests/check.sh",
        "benefit_check": {"check": "zero repeats", "due": "2026-11-30"},
        "observation_window": 28,
        "outcome_class": "reliability",
        "reversible": True,
        "auto_constructible": True,
        "auto_activatable": True,
        "size": "s",
        "est_list_usd": 10.0,
        "owner_minutes": 2,
        "maintenance_cost": "none",
        "proposed_route": "build",
        "privacy_class": "open",
        "wake_when": "predicates_met",
        "cooldown": None,
        "prior_ids": [],
        "supersedes": None,
        "found_by": "fable",
        "also_found_by": [],
        "status": {"proposal": "proposed", "execution": None, "outcome": None},
        "action_version": action_version,
        "target_scope": tscope,
        "action_id": aid,
    }
    f.update(kw)
    probs = schema.validate("finding", f)
    assert not probs, f"invalid test fixture finding {fid}: {probs}"
    return f


# Set up North Star via sextant (control_slots_per_week=0 so eligible builds stay in routes.build)
subprocess.run([sys.executable, str(SEXTANT), "north-star", "init", "--force"], check=True, capture_output=True)
ns_p = T / "cfg" / "sextant" / "north-star.json"
ns_d = json.loads(ns_p.read_text(encoding="utf-8"))
ns_d["goals"] = [{"id": "g1", "outcome": "Reliable loop", "measure": "G6", "horizon": "2026-Q4", "priority": 1}]
ns_d["caps"]["control_slots_per_week"] = 0
ns_d["caps"]["builds_per_week"] = 3
ns_p.write_text(json.dumps(ns_d, indent=2) + "\n", encoding="utf-8")

# Set up scratch git repos and registry
repo_open = T / "proj" / "s-open"
repo_quiet = T / "proj" / "s-quiet"
repo_late = T / "proj" / "s-late"
repo_secret = T / "proj" / "s-secret-vault"
for rp in (repo_open, repo_quiet, repo_late, repo_secret):
    mk_git_repo(rp)

reg_file = T / "repos.json"
os.environ["CLAUDE_REPOS_JSON"] = str(reg_file)

print("1. Torn registry fails closed")
reg_file.write_text("{torn-registry\n", encoding="utf-8")
r_torn = run_evolve("reconcile", "--cycle", "2026-W45", "--now", "2026-11-02T02:05:00Z")
check(r_torn.returncode, 2, "torn registry exits 2 (fails closed)")
check((T / "logs" / "evolve-barrier-latest.json").exists(), False, "  writes no barrier record on torn registry")

# Write valid registry with open, quiet, not_due, late, and confidential scopes
reg_doc = {
    "repos": {
        "s-open": {"path": str(repo_open)},
        "s-quiet": {"path": str(repo_quiet)},
        "s-late": {"path": str(repo_late)},
        "s-secret-vault": {"path": str(repo_secret)},
    },
    "scopes": {
        "s-open": {"repos": ["s-open"]},
        "s-quiet": {"repos": ["s-quiet"]},
        "s-notdue": {"repos": ["s-open"], "not_due": True},
        "s-late": {"repos": ["s-late"]},
        "s-secret-vault": {"repos": ["s-secret-vault"], "confidential": True},
    },
}
reg_file.write_text(json.dumps(reg_doc, indent=2) + "\n", encoding="utf-8")

state_dir = T / "logs" / "aurora" / "evolve"
# Stand-in scope-pass verifier that checks exact arguments (`receipt s-secret-vault --day 2026-11-01`)
sp_calls = T / "sp_calls.log"
sp_mode = T / "sp_mode"
sp_mode.write_text("ok", encoding="utf-8")
sp_stub = T / "stub_scope_pass.py"
sp_stub.write_text(
    "import pathlib, sys\n"
    f"pathlib.Path({str(sp_calls)!r}).open('a').write(' '.join(sys.argv[1:]) + '\\n')\n"
    "args = sys.argv[1:]\n"
    "if len(args) < 2 or args[0] != 'receipt' or args[1] != 's-secret-vault' or '--day' not in args:\n"
    "    sys.stderr.write('unexpected scope-pass args: ' + repr(args) + '\\n')\n"
    "    raise SystemExit(2)\n"
    f"mode = pathlib.Path({str(sp_mode)!r}).read_text().strip()\n"
    "if mode == 'held': raise SystemExit(3)\n"
    "if mode == 'tampered': raise SystemExit(1)\n"
    "raise SystemExit(0)\n",
    encoding="utf-8",
)
os.environ["EVOLVE_SCOPE_PASS"] = str(sp_stub)

# Populate s-open complete receipt & finding
(repo_open / "evolve").mkdir(parents=True, exist_ok=True)
f_open = mk_finding("fix-open-lint", "s-open", paths=["src/lint.py"])
(repo_open / "evolve" / "2026-11-01-receipt.json").write_text(json.dumps({
    "receipt": "complete", "scope": "s-open", "cycle": "2026-W45", "day": "2026-11-01",
    "cutoff": "2026-11-01T23:59:59Z", "cost_usd": 4.5,
}), encoding="utf-8")
(repo_open / "evolve" / "2026-11-01.findings.json").write_text(json.dumps({
    "version": 1, "scope": "s-open", "cycle": "2026-W45", "cutoff": "2026-11-01T23:59:59Z",
    "findings": [f_open],
}), encoding="utf-8")

# Populate s-quiet with FALSE manifest first -> verify quiet fails when quiet_ok is False!
(state_dir / "manifests").mkdir(parents=True, exist_ok=True)
bad_m_bytes = json.dumps({"scope": "s-quiet", "quiet_ok": False}, sort_keys=True, separators=(",", ":")).encode("utf-8")
(state_dir / "manifests" / "s-quiet.opening.json").write_bytes(bad_m_bytes)
(repo_quiet / "evolve").mkdir(parents=True, exist_ok=True)
(repo_quiet / "evolve" / "2026-11-01-receipt.json").write_text(json.dumps({
    "receipt": "quiet", "scope": "s-quiet", "cycle": "2026-W45", "day": "2026-11-01",
    "manifest_sha": hashlib.sha256(bad_m_bytes).hexdigest(),
}), encoding="utf-8")

# Populate confidential upstream neutral finding (using neutral scope_marker!)
pub_secret = common.scope_marker("s-secret-vault")
safe_secret = pub_secret.replace(":", "-")
(state_dir / "upstream" / safe_secret).mkdir(parents=True, exist_ok=True)
f_conf = mk_finding("conf-hygiene", pub_secret, privacy_class="confidential", proposed_route="propose", reversible=False)
(state_dir / "upstream" / safe_secret / "2026-11-01.findings.json").write_text(json.dumps({
    "version": 1, "scope": pub_secret, "cycle": "2026-W45", "cutoff": "2026-11-01T23:59:59Z",
    "findings": [f_conf],
}), encoding="utf-8")

print("2. Receipt verification (quiet manifest false vs true, confidential via scope-pass, deadline wait)")
# With quiet_ok=False and s-late missing, force a check at 01:00Z first: without --force it must exit 3!
r_wait = run_evolve("reconcile", "--cycle", "2026-W45", "--now", "2026-11-02T01:00:00Z", "--json")
check(r_wait.returncode, 3, "before Monday 02:00 deadline with missing scopes: exits 3")
has(r_wait.stderr, "the next step waits for a run to end", "  deadline wait keeps waiting words")
wait_payload = json.loads(r_wait.stdout)
check(wait_payload["statuses"]["s-quiet"], "failed", "  quiet receipt with quiet_ok=False fails verification")
check("s-quiet" in wait_payload["missing"], True, "  unverified quiet scope counted in missing")
check((T / "logs" / "evolve-barrier-latest.json").exists(), False, "  writes no barrier record while waiting")

# Now fix s-quiet's manifest to quiet_ok=True and test tampered confidential export first
good_m_bytes = json.dumps({"scope": "s-quiet", "quiet_ok": True}, sort_keys=True, separators=(",", ":")).encode("utf-8")
(state_dir / "manifests" / "s-quiet.opening.json").write_bytes(good_m_bytes)
(repo_quiet / "evolve" / "2026-11-01-receipt.json").write_text(json.dumps({
    "receipt": "quiet", "scope": "s-quiet", "cycle": "2026-W45", "day": "2026-11-01",
    "manifest_sha": hashlib.sha256(good_m_bytes).hexdigest(),
}), encoding="utf-8")

sp_mode.write_text("tampered", encoding="utf-8")
r_tamp = run_evolve("reconcile", "--cycle", "2026-W45", "--now", "2026-11-02T01:30:00Z", "--json")
check(r_tamp.returncode, 3, "tampered confidential receipt fails verification before deadline")
tamp_p = json.loads(r_tamp.stdout)
check(tamp_p["statuses"]["s-quiet"], "quiet", "  verified quiet receipt has status 'quiet'")
check("s-quiet" in tamp_p["missing"], False, "  verified quiet receipt is NEVER treated as missing")
check(tamp_p["statuses"]["s-secret-vault"], "failed", "  tampered confidential export marked failed under its scope name")
check("s-secret-vault" in tamp_p["missing"], True, "  tampered confidential scope named in missing")

print("3. Past Monday deadline: incomplete view proceeds, writes barrier record, names scope in status while keeping findings/action_id on marker")
sp_mode.write_text("ok", encoding="utf-8")
r_dl = run_evolve("reconcile", "--cycle", "2026-W45", "--now", "2026-11-02T02:05:00Z", "--json")
check(r_dl.returncode, 0, "at/past Monday 02:00 deadline: proceeds with incomplete view (exit 0)")
res_dl = json.loads(r_dl.stdout)
barrier_p = T / "logs" / "evolve-barrier-latest.json"
check(barrier_p.is_file(), True, "writes evolve-barrier-latest.json in log dir")
bdoc = json.loads(barrier_p.read_text(encoding="utf-8"))
plan_p = Path(res_dl["plan_file"])
cand_p = Path(res_dl["candidates_file"])
check(bdoc["cycle"], "2026-W45", "  barrier records cycle")
check(bdoc["incomplete_view"], True, "  barrier records incomplete_view=True")
check(bdoc["missing"], ["s-late"], "  barrier lists only s-late as missing (quiet, complete, not_due, confidential all clear)")
check(bdoc["statuses"]["s-secret-vault"], "complete", "  barrier statuses name confidential scope directly")
check(bdoc["plan_sha"], hashlib.sha256(plan_p.read_bytes()).hexdigest(), "  barrier plan_sha matches exact SHA-256 of plan.json")
has(sp_calls.read_text(encoding="utf-8"), "receipt s-secret-vault --day 2026-11-01", "  invoked scope-pass receipt on confidential scope")

cand_doc = json.loads(cand_p.read_text(encoding="utf-8"))
conf_cands = [c for c in cand_doc["candidates"] if c["id"] == "conf-hygiene"]
check(len(conf_cands) == 1 and conf_cands[0]["scope"] == pub_secret and conf_cands[0]["target_scope"] == pub_secret and conf_cands[0]["action_id"] == f_conf["action_id"], True,
      "  confidential finding scope, target_scope and action_id stay byte-compatible on scope_marker")
hasnt(plan_p.read_text(encoding="utf-8"), "s-secret-vault", "  plan.json findings keep scope_marker (no raw confidential scope name)")

print("4. Late receipt revises same cycle without re-firing already-started action_id")
# Persist f_open's action_id as started in 2026-W45
r_rec = run_evolve("reconcile", "--record-action", f_open["action_id"], "--kind", "seed",
                   "--ref", f"claude/yard-a/evolve-{f_open['action_id']}", "--cycle", "2026-W45",
                   "--now", "2026-11-02T02:10:00Z")
check(r_rec.returncode, 0, "--record-action persists start row before seed")
r_nocyc = run_evolve("reconcile", "--record-action", "00000000000000c1", "--kind", "seed", "--now", "2026-11-08T20:00:00Z")
check(r_nocyc.returncode, 2, "--record-action without --cycle is refused (a Sunday's own week is not the plan's)")
starts_lines = [json.loads(l) for l in (state_dir / "starts.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
check(schema.validate("start", starts_lines[0]), [], "  persisted start row matches evolve START schema")

# Late scope s-late arrives at 03:00Z!
(repo_late / "evolve").mkdir(parents=True, exist_ok=True)
f_late = mk_finding("fix-late-bug", "s-late", paths=["src/late.py"])
(repo_late / "evolve" / "2026-11-01-receipt.json").write_text(json.dumps({
    "receipt": "complete", "scope": "s-late", "cycle": "2026-W45", "day": "2026-11-01",
    "cutoff": "2026-11-01T23:59:59Z", "cost_usd": 3.0,
}), encoding="utf-8")
(repo_late / "evolve" / "2026-11-01.findings.json").write_text(json.dumps({
    "version": 1, "scope": "s-late", "cycle": "2026-W45", "cutoff": "2026-11-01T23:59:59Z",
    "findings": [f_late],
}), encoding="utf-8")

r_late = run_evolve("reconcile", "--cycle", "2026-W45", "--now", "2026-11-02T03:00:00Z", "--json")
check(r_late.returncode, 0, "late arrival re-runs reconcile on 2026-W45")
bdoc_late = json.loads(barrier_p.read_text(encoding="utf-8"))
cand_late = json.loads(cand_p.read_text(encoding="utf-8"))
plan_late = json.loads(plan_p.read_text(encoding="utf-8"))
check((bdoc_late["incomplete_view"], bdoc_late["missing"]), (False, []), "  barrier updates to complete view (missing=[])")
check(bdoc_late["plan_sha"] != bdoc["plan_sha"], True, "  barrier plan_sha updates for revised plan")
check(f_open["action_id"] in cand_late["already_started_in_cycle"], True, "  already-started action_id recorded in already_started_in_cycle")
check([i["finding_id"] for i in plan_late["routes"]["build"]], ["fix-late-bug"],
      "  revised plan builds only the newly arrived finding and never re-fires fix-open-lint")

print("5. Crash recovery (pre-seed vs post-seed crash), next-week retry refusal vs bumped action_version, rejections & 90d cooldown")
f_crash_seeded = mk_finding("crash-after-seed", "s-open", paths=["src/cs.py"])
f_crash_clean = mk_finding("crash-before-seed", "s-open", paths=["src/cc.py"])
f_rejected = mk_finding("owner-said-no", "s-open", paths=["src/no.py"])
f_killed = mk_finding("killed-idea", "s-open", paths=["src/k.py"])

# Persist both crash actions with NO --ref (simulating crash before ref recorded)
run_evolve("reconcile", "--record-action", f_crash_seeded["action_id"], "--kind", "seed", "--cycle", "2026-W45", "--now", "2026-11-02T03:05:00Z")
run_evolve("reconcile", "--record-action", f_crash_clean["action_id"], "--kind", "seed", "--cycle", "2026-W45", "--now", "2026-11-02T03:05:00Z")
# Create actual git seed branch ONLY for f_crash_seeded!
subprocess.run(["git", "-C", str(repo_open), "branch", f"claude/yard-a/evolve-{f_crash_seeded['action_id']}"], check=True)

# Write prior rejection and 90-day kill cooldown in decisions.jsonl
(state_dir / "decisions.jsonl").write_text(
    json.dumps({"action_id": f_rejected["action_id"], "verdict": "declined", "date": "2026-10-20"}) + "\n" +
    json.dumps({"finding_id": "killed-idea", "verdict": "kill", "cooldown_days": 90, "date": "2026-10-01"}) + "\n",
    encoding="utf-8",
)

(repo_open / "evolve" / "2026-11-01.findings.json").write_text(json.dumps({
    "version": 1, "scope": "s-open", "cycle": "2026-W45", "cutoff": "2026-11-01T23:59:59Z",
    "findings": [f_crash_seeded, f_crash_clean, f_rejected, f_killed],
}), encoding="utf-8")

r_cr = run_evolve("reconcile", "--cycle", "2026-W45", "--now", "2026-11-02T03:15:00Z", "--json")
check(r_cr.returncode, 0, "crash-recovery reconcile exits 0")
cand_cr = json.loads(cand_p.read_text(encoding="utf-8"))
reasons_cr = {x["finding_id"]: x["reason"] for x in cand_cr["reconciled_out"]}
check(reasons_cr.get("crash-after-seed"), "crash_reconciled_active",
      "crash after pickup seed reconciles against git branch and skips duplicate seed")
check(reasons_cr.get("owner-said-no"), "prior_rejection", "prior declined action_id is reconciled out")
check(reasons_cr.get("killed-idea"), "cooldown_90d", "finding inside 90-day kill cooldown is reconciled out")
elig_ids = sorted(c["id"] for c in cand_cr["candidates"])
check(elig_ids, ["conf-hygiene", "crash-before-seed", "fix-late-bug"],
      "eligible list computed")
check("crash-before-seed" in elig_ids, True,
      "crash before pickup seed (verified absent from git/queue/runs) safely retries in same cycle")

# Next week (2026-W46, Mon 2026-11-09): same action_version=1 of fix-open-lint is refused, bumped action_version=2 runs!
# Also advance past 90-day cooldown in 2027-W02 (Mon 2027-01-11 > 2026-10-01 + 90d = 2026-12-30) to prove cooldown expires!
f_open_v1_w46 = mk_finding("fix-open-lint", "s-open", cycle="2026-W46", date="2026-11-08", action_version=1, paths=["src/lint.py"])
f_open_v2_w46 = mk_finding("fix-open-lint", "s-open", cycle="2026-W46", date="2026-11-08", action_version=2, paths=["src/lint2.py"])
(repo_open / "evolve" / "2026-11-08-receipt.json").write_text(json.dumps({
    "receipt": "complete", "scope": "s-open", "cycle": "2026-W46", "day": "2026-11-08",
    "cutoff": "2026-11-08T23:59:59Z",
}), encoding="utf-8")
(repo_open / "evolve" / "2026-11-08.findings.json").write_text(json.dumps({
    "version": 1, "scope": "s-open", "cycle": "2026-W46", "cutoff": "2026-11-08T23:59:59Z",
    "findings": [f_open_v1_w46, f_open_v2_w46],
}), encoding="utf-8")

r_w46 = run_evolve("reconcile", "--cycle", "2026-W46", "--now", "2026-11-09T02:05:00Z", "--json")
check(r_w46.returncode, 0, "next week (2026-W46) reconcile exits 0")
res_w46 = json.loads(r_w46.stdout)
cand_w46 = json.loads(Path(res_w46["candidates_file"]).read_text(encoding="utf-8"))
check(any(x["action_id"] == f_open_v1_w46["action_id"] and x["reason"] == "already_started" for x in cand_w46["reconciled_out"]),
      True, "next week's retry of same action_version=1 is refused (cycle not in action_id)")
check([c["action_id"] for c in cand_w46["candidates"]], [f_open_v2_w46["action_id"]],
      "revised action (action_version=2) gets new action_id and runs")

print("6. Aurora rule-only routing when sextant is absent")
solo = T / "solo"
(solo / "modules").mkdir(parents=True, exist_ok=True)
shutil.copytree(R / "modules" / "regatta", solo / "modules" / "regatta")
shutil.copytree(R / "modules" / "aurora", solo / "modules" / "aurora")

# Prepare 2027-W02 findings: 1 maintenance (reliability), 1 overlapping maintenance, 1 strategic (product/delivery), plus expired cooldown killed-idea
f_maint_solo = mk_finding("solo-maint", "s-open", cycle="2027-W02", date="2027-01-10", lens="reliability", outcome_class="reliability", paths=["src/m.py"])
f_overlap_solo = mk_finding("solo-overlap", "s-open", cycle="2027-W02", date="2027-01-10", lens="reliability", outcome_class="reliability", paths=["src/m.py"], est_list_usd=20.0)
f_strat_solo = mk_finding("solo-strat", "s-open", cycle="2027-W02", date="2027-01-10", lens="product", outcome_class="delivery", paths=["src/s.py"])
f_cool_expired = mk_finding("killed-idea", "s-open", cycle="2027-W02", date="2027-01-10", lens="reliability", outcome_class="reliability", paths=["src/k2.py"])
(repo_open / "evolve" / "2027-01-10-receipt.json").write_text(json.dumps({
    "receipt": "complete", "scope": "s-open", "cycle": "2027-W02", "day": "2027-01-10",
    "cutoff": "2027-01-10T23:59:59Z",
}), encoding="utf-8")
(repo_open / "evolve" / "2027-01-10.findings.json").write_text(json.dumps({
    "version": 1, "scope": "s-open", "cycle": "2027-W02", "cutoff": "2027-01-10T23:59:59Z",
    "findings": [f_maint_solo, f_overlap_solo, f_strat_solo, f_cool_expired],
}), encoding="utf-8")

r_solo = run_evolve(
    "reconcile", "--cycle", "2027-W02", "--now", "2027-01-11T02:05:00Z", "--json",
    bin_path=solo / "modules" / "aurora" / "bin" / "evolve",
    env_extra={"REGATTA_HOME": str(solo)},
)
check(r_solo.returncode, 0, "aurora without sextant installed exits 0 in rule-only mode")
res_solo = json.loads(r_solo.stdout)
plan_solo = json.loads(Path(res_solo["plan_file"]).read_text(encoding="utf-8"))
check(plan_solo["mode"], "rule_only", "  plan.mode is 'rule_only'")
by_solo = {i["finding_id"]: i["route"] for i in plan_solo["items"]}
check(by_solo["solo-maint"], "build", "  rule-only builds reversible maintenance item")
check(by_solo["solo-overlap"], "park", "  rule-only parks second maintenance item with overlapping paths")
check(by_solo["solo-strat"], "park", "  rule-only parks strategic item when sextant is absent")
check("killed-idea" in by_solo, True, "  90-day kill cooldown expires after 90 days")

print("7. The landing review's fixes: the rule-only meter, soundings' own ledger path")
import reconcilelib  # noqa: E402
import datetime as _dt  # noqa: E402
_mon, _sun = _dt.date(2026, 11, 2), _dt.date(2026, 11, 8)
check(reconcilelib._repo_resolves(common, {"target_scope": "no-such-scope", "physical": "none"}), False,
      "rule-only: a target repo that does not resolve parks, a retired `physical` key no stand-in for it")
check(reconcilelib._repo_resolves(common, {"repo": str(repo_open), "physical": "ha"}), True,
      "rule-only: a resolving repo passes, its retired `physical` key read as nothing")
os.environ["USAGE_DATA"] = str(T / "no-usage-here")
check(reconcilelib._rule_only_claude_spend(common, _mon, _sun)["status"], "unknown",
      "rule-only: a missing usage-report folder reads unknown, never $0")
ur = T / "usage-r" / "yard-r" / "calls"
ur.mkdir(parents=True, exist_ok=True)
(ur / "2026-11-02.csv").write_text(
    "day,project,skill,cost,branch\n"
    "2026-11-02,/p/regatta,,7.25,claude/yard-r/2026-11-02-evolve-00000000000000ef\n"
    "2026-11-02,/p/regatta,,99.00,claude/yard-r/2026-11-02-evolve-s6-portfolio\n",
    encoding="utf-8")
os.environ["USAGE_DATA"] = str(T / "usage-r")
_m = reconcilelib._rule_only_claude_spend(common, _mon, _sun)
check((_m["status"], _m["spent_list_usd"]), ("ok", 7.25),
      "  usage-report's `cost` column, the loop's evolve-<action_id> branch only")
os.environ.pop("USAGE_DATA", None)
check(reconcilelib.norm_path("./.helloworld/x"), ".helloworld/x", "norm_path keeps a leading dot")
_bp = reconcilelib.route_by_rule_alone(common, {"candidates": [{
    "action_id": "00000000000000bp", "id": "bad-paths", "scope": "s-open", "outcome_class": "reliability",
    "reversible": True, "auto_constructible": True, "acceptance_check": "bash tests/check.sh",
    "paths": "modules/regatta/bin/gate"}]}, "2026-W45", _dt.datetime(2026, 11, 2, 2, 5, tzinfo=_dt.timezone.utc))
check(_bp["items"][0]["route"], "propose", "rule-only: a bare-string `paths` reads as Ring 0, an owner proposal")
for _wide in (["modules/"], ["."], ["modules/regatta/hooks"], ["/modules/helloworld/bin/helloworld"]):
    _bw = reconcilelib.route_by_rule_alone(common, {"candidates": [{
        "action_id": "00000000000000bw", "id": "wide-paths", "scope": "s-open", "outcome_class": "reliability",
        "reversible": True, "auto_constructible": True, "acceptance_check": "bash tests/check.sh",
        "paths": _wide}]}, "2026-W45", _dt.datetime(2026, 11, 2, 2, 5, tzinfo=_dt.timezone.utc))
    check(_bw["items"][0]["route"], "propose", "  rule-only: paths %s read as Ring 0" % _wide)
for _ns, _want in (("sextant/north-star.json", True), ("reports/north-star.json", True), ("reports/x.json", False)):
    _bn = reconcilelib.route_by_rule_alone(common, {"candidates": [{
        "action_id": "00000000000000b5", "id": "ns-paths", "scope": "s-open", "outcome_class": "reliability",
        "reversible": True, "auto_constructible": True, "acceptance_check": "bash tests/check.sh",
        "paths": [_ns]}]}, "2026-W45", _dt.datetime(2026, 11, 2, 2, 5, tzinfo=_dt.timezone.utc))
    check(_bn["items"][0]["route"] == "propose", _want, "  rule-only: %s is %san owner proposal" % (_ns, "" if _want else "not "))
_pl = R / "modules" / "sextant" / "lib" / "portfoliolib.py"
if _pl.is_file():
    import ast as _ast
    def _fn_src(path, name):
        src = path.read_text(encoding="utf-8")
        node = next(n for n in _ast.parse(src).body if isinstance(n, _ast.FunctionDef) and n.name == name)
        return _ast.get_source_segment(src, node)
    for _name in ("path_hits",):
        check(_fn_src(D / "lib" / "reconcilelib.py", _name) == _fn_src(_pl, _name), True,
              "  reconcilelib's %s is portfoliolib's, word for word" % _name)
os.environ["SOUNDINGS_QUEUE"] = str(T / "pool" / "soundings.json")
check(reconcilelib.soundings_paths(common)[1], T / "pool" / "soundings-starts.jsonl",
      "soundings' start ledger beside its queue, as soundings resolves it")
os.environ.pop("SOUNDINGS_QUEUE", None)

print("S5's receipt homes and cycle rule (the landing review)")
# `evolve record` / `evolve open --quiet-exit` write <state>/receipts/<label>/<day>-receipt.json; the findings
# sit in the records home's evolve/ (the vault for a vault-records scope). The Sunday pass names Monday's week.
cyc_sun = subprocess.run([sys.executable, "-c",
    "import importlib.machinery, sys; sys.argv=['evolve']; "
    "m = importlib.machinery.SourceFileLoader('evolve_mod', %r).load_module(); "
    "print(m.cycle_for_day('2026-11-08'), m.cycle_for_day('2026-11-09'))" % str(D / "bin" / "evolve")],
    capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
check(cyc_sun.stdout.split(), ["2026-W46", "2026-W46"], "a Sunday pass and a Monday pass both carry the Monday's week")
sd5 = T / "s5state"
vault5 = T / "s5vault"
f5 = mk_finding("s5-shape", "s-five", cycle="2026-W46", date="2026-11-08")
(sd5 / "receipts" / "s-five").mkdir(parents=True, exist_ok=True)
(sd5 / "receipts" / "s-five" / "2026-11-08-receipt.json").write_text(json.dumps({
    "receipt": "complete", "scope": "s-five", "cycle": "2026-W46", "day": "2026-11-08",
    "cutoff": "2026-11-08T21:00:00Z", "cost_usd": 0.4, "records_ref": "main", "manifest_sha": "0" * 64,
    "time": "2026-11-08T21:05:00Z"}), encoding="utf-8")
(vault5 / "evolve").mkdir(parents=True, exist_ok=True)
(vault5 / "evolve" / "2026-11-08.findings.json").write_text(json.dumps({
    "version": 1, "scope": "s-five", "cycle": "2026-W46", "cutoff": "2026-11-08T21:00:00Z", "findings": [f5]}),
    encoding="utf-8")
lens5 = json.loads((D / "lenses.json").read_text(encoding="utf-8"))
st5, fl5 = reconcilelib._verify_open_scope(
    common, {"repos": {}, "scopes": {}}, sd5, schema, lens5.get("outcome_classes"), set(),
    "s-five", {"repos": ["s-five"]}, "2026-W46", ["2026-11-08", "2026-11-09"], records_homes=[vault5])
check((st5, [f["id"] for f in fl5]), ("complete", ["s5-shape"]),
      "a receipt where evolve writes it, findings in the vault's evolve/: complete, its findings read")
# The anchor road: `evolve record` commits the findings to its records branch and removes the working copy.
anc6 = T / "s6anchor"
(anc6 / "evolve").mkdir(parents=True, exist_ok=True)
g6 = lambda *a: subprocess.run(["git", "-C", str(anc6)] + list(a), capture_output=True, text=True, check=True)
g6("init", "-q", "-b", "main"); g6("commit", "-q", "--allow-empty", "-m", "base")
g6("checkout", "-q", "-b", "claude/yard-a/2026-11-08-scope-pass")
f6 = mk_finding("s6-branch", "s-six", cycle="2026-W46", date="2026-11-08")
(anc6 / "evolve" / "2026-11-08.findings.json").write_text(json.dumps({
    "version": 1, "scope": "s-six", "cycle": "2026-W46", "cutoff": "2026-11-08T21:00:00Z", "findings": [f6]}),
    encoding="utf-8")
g6("add", "evolve"); g6("commit", "-q", "-m", "records"); g6("checkout", "-q", "main")
check((anc6 / "evolve" / "2026-11-08.findings.json").exists(), False, "  (the fixture: findings on the records branch only)")
(sd5 / "receipts" / "s-six").mkdir(parents=True, exist_ok=True)
(sd5 / "receipts" / "s-six" / "2026-11-08-receipt.json").write_text(json.dumps({
    "receipt": "complete", "scope": "s-six", "cycle": "2026-W46", "day": "2026-11-08",
    "cutoff": "2026-11-08T21:00:00Z", "cost_usd": 0.4, "records_ref": "claude/yard-a/2026-11-08-scope-pass",
    "manifest_sha": "0" * 64, "time": "2026-11-08T21:05:00Z"}), encoding="utf-8")
st6, fl6 = reconcilelib._verify_open_scope(
    common, {"repos": {}, "scopes": {}}, sd5, schema, lens5.get("outcome_classes"), set(),
    "s-six", {"repos": ["s-six"]}, "2026-W46", ["2026-11-08", "2026-11-09"], records_homes=[anc6])
check((st6, [f["id"] for f in fl6]), ("complete", ["s6-branch"]),
      "findings read from the receipt's records branch, where evolve record committed them")
# The records PR lands: sync.py archives the launched branch (refs/archive/…, then branch -D), and later the
# archive goes too, while the findings sit on the anchor's main (S6's third landing, round 1).
rb6 = "claude/yard-a/2026-11-08-scope-pass"
tip6 = g6("rev-parse", "refs/heads/" + rb6).stdout.strip()
g6("update-ref", "refs/archive/" + rb6, tip6); g6("branch", "-q", "-D", rb6)
st6a, fl6a = reconcilelib._verify_open_scope(
    common, {"repos": {}, "scopes": {}}, sd5, schema, lens5.get("outcome_classes"), set(),
    "s-six", {"repos": ["s-six"]}, "2026-W46", ["2026-11-08", "2026-11-09"], records_homes=[anc6])
check((st6a, [f["id"] for f in fl6a]), ("complete", ["s6-branch"]),
      "findings read from sync's archived copy once the records branch is launched and removed")
g6("update-ref", "-d", "refs/archive/" + rb6)
st6g, _ = reconcilelib._verify_open_scope(
    common, {"repos": {}, "scopes": {}}, sd5, schema, lens5.get("outcome_classes"), set(),
    "s-six", {"repos": ["s-six"]}, "2026-W46", ["2026-11-08", "2026-11-09"], records_homes=[anc6])
check(st6g, "failed", "  every ref gone and main without the findings: failed")
g6("update-ref", "refs/heads/main", tip6)   # the PR's merge onto main; the working tree is left without the file
check((anc6 / "evolve" / "2026-11-08.findings.json").exists(), False, "  (the fixture: findings in main's commit only)")
st6m, fl6m = reconcilelib._verify_open_scope(
    common, {"repos": {}, "scopes": {}}, sd5, schema, lens5.get("outcome_classes"), set(),
    "s-six", {"repos": ["s-six"]}, "2026-W46", ["2026-11-08", "2026-11-09"], records_homes=[anc6])
check((st6m, [f["id"] for f in fl6m]), ("complete", ["s6-branch"]),
      "findings read from the anchor's main once the records PR landed and its branch is gone")
op5 = sd5 / "manifests"
op5.mkdir(parents=True, exist_ok=True)
mq = json.dumps({"scope": "s-q5", "quiet_ok": True}, sort_keys=True, separators=(",", ":")).encode("utf-8")
(op5 / "s-q5.opening.json").write_bytes(mq)
(op5 / "s-q5.json").write_text('{"scope": "s-q5", "quiet_ok": true, "cutoff": "later"}', encoding="utf-8")
check(reconcilelib._quiet_manifest_verified(sd5, "s-q5", "s-q5", hashlib.sha256(mq).hexdigest()), True,
      "a quiet receipt verifies against the opening run's manifest, not the plain one a later coverage run rewrote")

print()
if fails == 0:
    print("evolve-reconcile: all passed")
    sys.exit(0)
print(f"evolve-reconcile: {fails} failed")
sys.exit(1)
PY
