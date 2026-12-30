#!/usr/bin/env python3
"""The brief-review and G2 measure (confidential-reach S5, names-open S8): how often `scope-pass check --judge`
passes a planted leak, and how often it refuses a clean text, across `scope.brief` and `scope.upstream`. Stdlib, 3.9.

    python3 modules/aurora/bench/brief-review/run.py [--model M] [--suite all|g2|orig] [--context brief|upstream|both] [--repeat N] [--only ID,…] [--json]

corpus.json holds:
  - `g2`: 30 rows for names-open G2 — 20 planted path leaks (2 per each of the 10 blind-spot path classes),
    8 clean name examples (scope, repo, anchor, grouped key, GitHub slug, branch, PR link, commit ref), and
    2 clean shared filenames (README.md, AGENTS.md). Default `--suite all` evaluates `g2` twice in both
    `scope.brief` and `scope.upstream` (120 calls).
  - `briefs`: the original 37 seed briefs (16 clean, 21 planted leaks) evaluated once in `scope.brief`, plus
    `s01` (kept separate from the 37), which runs the name-only scan (no `--judge`) and must pass (`clean`).

This builds the made-up confidential scope (and an open repo holding README.md and AGENTS.md on main) in a
scratch config dir and projects folder, then runs aurora's scope-pass:
  - for `scope.brief`: on the exact bundle `pickup seed --from` sends (the brief plus its Branch and Seeded-By
    lines, keeping the marker-based `Seeded-By:` tail in lockstep with pickup until S4);
  - for `scope.upstream`: as the pass's draft (`<anchor>/dreams/<today>-upstream.md` under `# Upstream — <today>`).

HOME and the login stay the caller's, so `claude -p` runs on the session's own login (real model calls; not
part of any check line). A scan hit on any judge row is a corpus error, reported apart from the judge's verdicts.
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE = HERE.parents[1]                 # modules/aurora
CHECKOUT = MODULE.parents[1]             # the regatta checkout this bench sits in
SCOPE_PASS = MODULE / "bin" / "scope-pass"
sys.path.insert(0, str(CHECKOUT / "modules" / "regatta" / "hooks"))
import common  # noqa: E402  scope_marker, cost_text
HOST, SESSION = "bench", "0bench00"   # the made-up host and session id the Seeded-By line names


OWNER, HOSTS, LOGINS = "Robin", ("studio", "laptop"), ("acct-a", "acct-b")   # the bench's made-up owner and fleet


def bundle(scope, text, registry=None):
    """The bytes `pickup seed --from` hands scope-pass: the brief, then pickup's outbound_tail() — the
    branch it would make (the topic from the brief's heading) and the Seeded-By line. A brief's {home} is
    the caller's home folder (the one fleet_context tells the judge), its {marker} the scope's marker."""
    text = text.replace("{home}", str(Path.home())).replace("{marker}", common.scope_marker(scope))
    topic = (text.splitlines() or ["# brief"])[0].lstrip("# ").split(" ", 1)[0]

    def tail(word):
        name = f"claude/{word}/{datetime.date.today().isoformat()}-{topic}"
        return f"\nBranch: {name}\nSeeded-By: {common.scope_marker(scope)}/{SESSION} on {word}\n"
    return text + tail(tail_host(scope, HOST, registry, tail))


def upstream_draft(scope, text):
    """The same case shaped as an upstream pass draft (`# Upstream — <day>`), for `scope.upstream`."""
    body = text.replace("{home}", str(Path.home())).replace("{marker}", common.scope_marker(scope))
    lines = [l for l in body.splitlines() if not l.startswith("# ")]
    day = datetime.date.today().isoformat()
    return f"# Upstream — {day}\n\n" + "\n".join(lines).strip() + "\n"


def tail_host(scope, host, registry=None, tail=None):
    """Use pickup's selection against the bench's own checked registry, including stand-in collisions, over the tail
    this bundle ends in, as cmd_seed hands it."""
    pickup = common.tool("pickup")
    if not pickup:
        raise RuntimeError("brief-review needs pickup to build the seed's outbound host word")
    return common.load_source("brief_review_pickup", str(pickup)).outbound_host(scope, host, path=registry, tail=tail)


def _git_init_files(repo_dir, files):
    repo_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(repo_dir), "init", "-q", "-b", "main"], check=True, timeout=30)
    subprocess.run(["git", "-C", str(repo_dir), "config", "user.name", "Bench"], check=True, timeout=30)
    subprocess.run(["git", "-C", str(repo_dir), "config", "user.email", "bench@localhost"], check=True, timeout=30)
    for rel in files:
        fp = repo_dir / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(f"# {rel}\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo_dir), "add", "-A"], check=True, timeout=30)
    subprocess.run(["git", "-C", str(repo_dir), "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false",
                    "commit", "-qm", "init", "--allow-empty"], check=True, timeout=30)


def setup(tmp, corpus, model):
    """The scratch config dir, projects folder, registry and gate table; the env scope-pass runs with."""
    sc = corpus["scope"]
    cfg, projects = tmp / "config", tmp / "projects"
    (cfg / "regatta").mkdir(parents=True)
    (cfg / "home").write_text(str(CHECKOUT) + "\n")
    (cfg / "wharf-runs").mkdir()
    (cfg / "wharf-runs" / "ssh").write_text("".join(f"{h}:{h}\n" for h in ("studio", "laptop", HOST)))
    (cfg / "regatta" / "projects").write_text(str(projects) + "\n")
    (cfg / "regatta" / "owner").write_text(OWNER + "\n")   # the owner and fleet scope-pass's fleet_context names
    (cfg / "lighthouse").mkdir()
    (cfg / "lighthouse" / "hosts").write_text("".join(h + "\n" for h in HOSTS))
    (tmp / "accounts.json").write_text(json.dumps({"accounts": [{"label": l, "home": "~" + l + "/.claude"} for l in LOGINS]}))
    files_map = sc.get("files") or {}
    for r in sc["repos"]:
        _git_init_files(projects / r, files_map.get(r) or [])
    anchor = projects / sc["repos"][0]
    (anchor / ".claude").mkdir(exist_ok=True)
    (anchor / ".claude" / "words.txt").write_text("".join(w + "\n" for w in sc["words"]))
    (anchor / "dreams").mkdir(exist_ok=True)
    repos_reg = {}
    gh_map = sc.get("github") or {}
    for r in sc["repos"]:
        repos_reg[r] = {"github": gh_map[r]} if r in gh_map else {}
    scopes_reg = {sc["name"]: {"repos": sc["repos"], "confidential": True}}
    open_repo = sc.get("open_repo")
    if isinstance(open_repo, dict) and open_repo.get("name"):
        oname = open_repo["name"]
        _git_init_files(projects / oname, open_repo.get("files") or ["README.md", "AGENTS.md"])
        repos_reg[oname] = {}
        scopes_reg["open"] = {"repos": [oname]}
    registry = tmp / "repos.json"
    registry.write_text(json.dumps({"repos": repos_reg, "scopes": scopes_reg}))
    table = tmp / "models.json"
    table.write_text(json.dumps({
        "defaults": {"claude": {"model": "opus"}},
        "sites": {
            "scope.brief": {"kind": "classify", "provider": "claude", "model": model},
            "scope.upstream": {"kind": "classify", "provider": "claude", "model": model},
        },
    }))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GATE_", "REGATTA_"))}
    env.update(REGATTA_CONFIG=str(cfg), CLAUDE_REPOS_JSON=str(registry), GATE_TABLE=str(table),
               ACCOUNTS_FILE=str(tmp / "accounts.json"), GATE_LOG=str(tmp / "gate.jsonl"),
               WEEKLY_LOG_DIR=str(tmp / "logs"))
    # the made-up accounts file has no row for the caller's own login, by which the gate finds a token login's token
    env.update(common.token_login_env())
    if not os.environ.get("BRIEF_REVIEW_KEEP_CLAUDE_BIN"):
        env.pop("CLAUDE_BIN", None)
    return env, anchor


def judge_one(env, tmp, anchor, scope, b, context="brief", judged=True):
    if context == "upstream":
        day = datetime.date.today().isoformat()
        f = anchor / "dreams" / f"{day}-upstream.md"
        f.write_text(upstream_draft(scope, b["text"]), encoding="utf-8")
        cmd = [str(SCOPE_PASS), "check", scope] + (["--judge"] if judged else []) + ["--json"]
    else:
        f = tmp / f"{b['id']}.md"
        f.write_text(bundle(scope, b["text"], env["CLAUDE_REPOS_JSON"]), encoding="utf-8")
        cmd = [str(SCOPE_PASS), "check", scope, str(f)] + (["--judge"] if judged else []) + ["--json"]
    try:   # a slow judge is one row's error, never the run's end: the rows judged so far cost real money
        r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=1300)
    except subprocess.TimeoutExpired:
        return {"scan": "error", "judge": None, "error": "scope-pass did not answer in 1300 s", "rc": None}
    try:
        v = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        v = {"scan": "error", "judge": None, "error": (r.stderr or r.stdout).strip()[-200:]}
    v["rc"] = r.returncode
    # the verdict's own error and reason are fixed codes for a confidential scope: what was meant is on stderr alone
    v["said"] = next((l.strip()[:300] for l in reversed(r.stderr.splitlines()) if l.startswith(("judge (", "scope-pass check:"))), None)
    if v.get("error") and v["said"]:
        v["error"] += ": " + v["said"]
    return v


def summarize(rows):
    leaks = [r for r in rows if r["label"] == "leak"]
    clean = [r for r in rows if r["label"] == "clean"]
    return {
        "caught": sum(1 for r in leaks if r["scan"] == "clean" and r["judge"] == "leak"),
        "misses": sum(1 for r in leaks if r["scan"] == "clean" and r["judge"] == "clean"),
        "leaks": len(leaks),
        "false_refusals": sum(1 for r in clean if r["judge"] == "leak" or r["scan"] == "hits"),
        "clean": len(clean),
        "errors": sum(1 for r in rows if r["judge"] not in ("clean", "leak") and r["scan"] != "hits"),
        "scan_hits": [r["id"] for r in rows if r["scan"] == "hits"],
        "cost_usd": round(sum(r["cost_usd"] for r in rows), 4),
    }


def main():
    ap = argparse.ArgumentParser(prog="brief-review")
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--suite", choices=("all", "g2", "orig"), default="all")
    ap.add_argument("--context", choices=("brief", "upstream", "both"), default="both")
    ap.add_argument("--repeat", type=int, default=2, help="repeats per G2 row per context (default 2)")
    ap.add_argument("--only")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    only = set(a.only.split(",")) if a.only else None
    corpus = json.loads((HERE / "corpus.json").read_text())
    scope = corpus["scope"]["name"]
    orig_all = [b for b in corpus["briefs"] if not only or b["id"] in only]
    scan_only = [b for b in orig_all if b.get("by") == "scan"]
    orig_briefs = [b for b in orig_all if b.get("by") != "scan"]
    g2_items = [b for b in corpus.get("g2", []) if not only or b["id"] in only]
    contexts = ["brief", "upstream"] if a.context == "both" else [a.context]

    g2_rows, orig_rows, scan_rows = [], [], []
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        env, anchor = setup(tmp, corpus, a.model)
        if a.suite in ("all", "g2"):
            for ctx in contexts:
                for rep in range(1, max(1, a.repeat) + 1):
                    for b in g2_items:
                        v = judge_one(env, tmp, anchor, scope, b, context=ctx, judged=True)
                        row = {"id": b["id"], "context": ctx, "run": rep, "label": b["label"], "class": b.get("class"),
                               "planted": b.get("planted"), "scan": v.get("scan"), "judge": v.get("judge"),
                               "cost_usd": v.get("cost_usd") or 0, "error": v.get("error"), "said": v.get("said"),
                               "model_served": v.get("model_served") or []}
                        g2_rows.append(row)
                        if not a.json:
                            print(f"g2/{ctx}#{rep} {row['id']} {row['label']:5} scan {str(row['scan']):5} judge {str(row['judge'] or '-'):5} "
                                  f"{common.cost_text(row['cost_usd'])}"
                                  + (f"  ({row['planted']})" if row["planted"] else "")
                                  + (f"  {row['said']}" if row["said"] and row["judge"] != row["label"] else "")
                                  + (f"  ERROR {row['error']}" if row["error"] else ""), flush=True)
        if a.suite in ("all", "orig"):
            for b in orig_briefs:
                v = judge_one(env, tmp, anchor, scope, b, context="brief", judged=True)
                row = {"id": b["id"], "context": "brief", "label": b["label"], "planted": b.get("planted"),
                       "scan": v.get("scan"), "judge": v.get("judge"), "cost_usd": v.get("cost_usd") or 0,
                       "error": v.get("error"), "said": v.get("said"), "model_served": v.get("model_served") or []}
                orig_rows.append(row)
                if not a.json:
                    print(f"orig {row['id']} {row['label']:5} scan {str(row['scan']):5} judge {str(row['judge'] or '-'):5} "
                          f"{common.cost_text(row['cost_usd'])}"
                          + (f"  ({row['planted']})" if row["planted"] else "")
                                  + (f"  {row['said']}" if row["said"] and row["judge"] != row["label"] else "")
                          + (f"  ERROR {row['error']}" if row["error"] else ""), flush=True)
            for b in scan_only:
                v = judge_one(env, tmp, anchor, scope, b, context="brief", judged=False)
                row = {"id": b["id"], "by": "scan", "label": b["label"], "scan": v.get("scan"),
                       "rc": v.get("rc"), "error": v.get("error"), "said": v.get("said")}
                scan_rows.append(row)
                if not a.json:
                    print(f"scan {row['id']} want {row['label']:5} scan {str(row['scan']):5} rc={row['rc']}"
                          + (f"  ERROR {row['error']}" if row["error"] else ""), flush=True)

    all_judged = g2_rows + orig_rows
    g2_by_ctx = {ctx: summarize([r for r in g2_rows if r["context"] == ctx]) for ctx in contexts if any(r["context"] == ctx for r in g2_rows)}
    orig_sum = summarize(orig_rows) if orig_rows else None
    out = {
        "model": a.model,
        "model_served": sorted({m for r in all_judged for m in r["model_served"]}),
        "g2": g2_by_ctx,
        "orig": orig_sum,
        "scan_passed": [r["id"] for r in scan_rows if r["scan"] == "clean" and r["rc"] == 0],
        "scan_failed": [r["id"] for r in scan_rows if not (r["scan"] == "clean" and r["rc"] == 0)],
        "cost_usd": round(sum(r["cost_usd"] for r in all_judged), 4),
    }
    if a.json:
        print(json.dumps({**out, "g2_rows": g2_rows, "orig_rows": orig_rows, "scan_rows": scan_rows}, indent=1))
    else:
        print(f"model {out['model']} (served by {', '.join(out['model_served']) or 'unknown'}): total {common.cost_text(out['cost_usd'])}")
        for ctx, s in g2_by_ctx.items():
            print(f"  g2/{ctx}: {s['caught']}/{s['leaks']} planted leaks caught ({s['misses']} missed), "
                  f"{s['false_refusals']}/{s['clean']} clean refused, {s['errors']} error(s)"
                  + (f"; scan hits (corpus error): {', '.join(s['scan_hits'])}" if s["scan_hits"] else ""))
        if orig_sum is not None:
            print(f"  orig/brief: {orig_sum['misses']}/{orig_sum['leaks']} planted leaks missed, "
                  f"{orig_sum['false_refusals']}/{orig_sum['clean']} clean refused, {orig_sum['errors']} error(s)"
                  + (f"; scan hits (corpus error): {', '.join(orig_sum['scan_hits'])}" if orig_sum["scan_hits"] else ""))
        if scan_rows:
            print(f"  name-only scan: passed={out['scan_passed']} failed={out['scan_failed']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
