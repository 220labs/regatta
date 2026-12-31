"""ops_pr_read: how the pull-request round (`ops prs`, lib/ops_prs.py) reads the repository (docs/pr-desk-2026-12-14.md,
S7). Loaded by ops_prs, which hands on bin/ops as `o`. One call, `read`: one Claude turn in wharf's council sandbox, on
the whole tree at the pull request's head and its whole diff.

  the source   base and head are fetched by their commit ids from the base repo on GitHub (a fork's head is there too, by
               its pull ref) into a scratch repo, one commit deep; no clone of the repo is needed on the host. The base is
               the merge base GitHub's compare names, so `base..tip` is the diff the pull request shows. The head is the
               one the round was asked for, by its id: the review is posted on what was read, wherever the branch moved
  the copy     council's box_copy: git writes both trees into a repo of two commits, `base` and `tip`, tip checked out; the
               vendors' own config files taken out of the checkout (in git still), a tree holding an env file or a vault
               folder refused
  the turn     council's Claude arm, read-only (run_claude's `read_only`): its seatbelt, no write tool, no web, no
               connector, no GitHub login in reach, the Claude login withdrawn at its first request. The one repo is all it
               holds: a second one's code could be quoted in a public reply
  the outcome  `state`: ok (its `text`); failed, a fault of this pull request's own (its tree, its tenant, a commit GitHub
               does not serve, a timeout, a turn that broke), which costs it a try; held, one every round here shares (no
               seatbelt, no council, a fence found broken before or in the turn, a CLI that dies as it starts, a login,
               GitHub out of reach), which holds the pass. Never a smaller view in its place
"""
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

import ops_judge

HEX40 = re.compile(r"[0-9a-f]{40}")
FETCH_S = 300        # s one fetch of two trees may take
PHASE, ARM = "round", "claude"   # the run dir's folders, as council names an arm's
# council's words for a turn whose fence did not hold (F5's init line, F7's withdrawal): the next one starts into the same
FENCE_BROKE = re.compile(r"claude's init lists |the login was never withdrawn")


def remote(slug):
    return "https://github.com/%s.git" % slug


def git(o, repo, *args, timeout=60):  # cq: git-wrapper a scratch repo, no config of the host read, gh as its one login
    """(exit code, stderr's last line) of one git call on the scratch REPO: none of the caller's git settings or hooks,
    and gh's own login for GitHub alone. A timeout raises."""
    gh = os.environ.get("LIGHTHOUSE_OPS_GH") or "gh"
    env = {k: v for k, v in o.child_env().items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")
    helper = "credential.https://github.com.helper=!%s auth git-credential" % shlex.quote(shutil.which(gh) or gh)
    r = subprocess.run(["git", "-c", "core.hooksPath=" + os.devnull, "-c", "gc.auto=0", "-c", "maintenance.auto=false",
                        "-c", helper, "-C", repo, *args], capture_output=True, text=True, errors="replace",
                       timeout=timeout, stdin=subprocess.DEVNULL, env=env)
    return r.returncode, ((r.stderr or "").strip().splitlines() or [""])[-1][:200]


def merge_base(o, slug, pr):
    """(merge base, head, None) of the pull request, or (None, None, (state, why))."""
    base, head = (str((pr.get(k) or {}).get("sha") or "") for k in ("base", "head"))
    if not HEX40.fullmatch(base) or not HEX40.fullmatch(head):
        return None, None, ("failed", "GitHub named no base or no head commit")
    try:
        d = o.gh_json("repos/%s/compare/%s...%s?per_page=1" % (slug, base, head), jq="{sha: .merge_base_commit.sha}")
    except o.Refused as e:
        # an answer with a status is this pair's own (no common history, a head gone, a diff that took GitHub too long: 500).
        # A login or a rate limit, a gateway that is down, and no answer at all, are every round's
        own = getattr(e, "status", None) not in (None, 401, 403, 429, 502, 503, 504)
        return None, None, ("failed" if own else "held", "the merge base did not read: %s" % e)
    got = str(d.get("sha") or "") if isinstance(d, dict) else ""
    if not HEX40.fullmatch(got):
        return None, None, ("failed", "GitHub named no merge base")
    return got, head, None


def fetch(o, slug, shas, repo):
    """SHAS of SLUG into the new scratch REPO, one commit deep: None, or (state, why)."""
    try:
        code, said = git(o, repo, "init", "-q", "--bare", "--template=")
        if not code:
            code, said = git(o, repo, "fetch", "-q", "--depth=1", "--no-tags", "--no-recurse-submodules",
                             "--no-write-fetch-head", remote(slug), *dict.fromkeys(shas), timeout=FETCH_S)
    except subprocess.TimeoutExpired:
        return "held", "git did not fetch the pull request in %d s" % FETCH_S
    except OSError as e:
        return "held", "git did not start (%s)" % type(e).__name__
    if code:
        return ("failed" if "not our ref" in said else "held", "git could not fetch the pull request (exit %d): %s" % (code, said))
    return None


def spoke(d):
    """The turn's CLI wrote to its log in the arm's folder D: it started, whatever came of it."""
    log = os.path.join(d or "", "claude.jsonl")
    return bool(d) and os.path.isfile(log) and os.path.getsize(log) > 0


def turn(o, c, row, cfg, repo, commits, own_paths, prompt, timeout):
    """The Claude arm of council C on COMMITS of REPO: its record, `state` ok, failed, timeout or held. CFG: the login's
    config dir, None for the caller's own. OWN_PATHS: the repo's place here, whose tenancy the login must meet."""
    rec = {"arm": ARM, "site": row.get("site"), "provider": "claude", "observed": {}, "login": None, "cost": {},
           "state": None, "why": None, "requested": {"model": row.get("model"), "effort": row.get("effort")}}
    top = d = got = None
    with ops_judge.turn_env(c, "ops-prs"):
        if os.environ.get("CLAUDE_BIN"):
            os.environ["COUNCIL_CLAUDE"] = os.environ["CLAUDE_BIN"]   # the CLI gate_flags judged is the one started
        try:
            why = c.tenancy_why(cfg, own_paths)
            if why:   # a refusal is this repo's own; a tool that gave no answer is the host's
                return dict(rec, state="held" if "could not answer (" in why else "failed", why=why)
            # no commit named: the spawn gate judges this caller's folders, never a review file in a stranger's tree
            why, user = c.arm_gates(row, rec, [], {}, repo, "", cfg)
            if why:
                return dict(rec, state="held", why=why)
            top = c.fence_root(None)
            d = os.path.join(top, PHASE, ARM)
            box = os.path.join(d, "box")
            os.makedirs(box, mode=0o700)
            try:
                copy, _, _ = c.box_copy(box, repo, commits, keep_git=True)
            except (c.Refused, c.CopyFailed) as e:   # the tree itself: an env file in it, a path git will not write
                return dict(rec, state="failed", why=str(e))
            except (ValueError, subprocess.TimeoutExpired) as e:   # a name that is no UTF-8, a tree too large to copy
                return dict(rec, state="failed", why="the copy: %s: %s" % (type(e).__name__, str(e)[:300]))
            with open(os.path.join(copy, ".git", "info", "attributes"), "a", encoding="utf-8") as f:
                f.write("* !diff\n")   # over the tree's own `-diff`, by which a pull request could blank its change
            got = c.run_claude(rec, row, prompt, d, box, timeout, cfg, False, user=user, read_only=True)
            if got.get("state") == "failed" and (not spoke(d) or FENCE_BROKE.search(got.get("why") or "")):
                return dict(got, state="held")
            return got
        except Exception as e:   # cq: broad-except council's and vendorbox's refusals, a CLI that would not start
            return dict(rec, state="failed" if spoke(d) else "held", why="%s: %s" % (type(e).__name__, str(e)[:300]))
        finally:
            if top:
                c.drop_boxes(top, PHASE)
                if got and got.get("state") == "ok":   # its log holds what it read of the repository; a failed one's stays
                    shutil.rmtree(top, ignore_errors=True)


def read(o, row, cfg, slug, key, pr, prompt, timeout):
    """One read-only turn on PROMPT over pull request PR of SLUG (KEY: its registry key, or None): {"state", "why",
    "text", "cost", "opened", "seconds"}. Ends the process, its boxes dropped, when a signal stopped the turn."""
    t0 = time.monotonic()

    def out(state, why, rec=None):
        rec = rec or {}
        try:
            cost = float((rec.get("cost") or {}).get("usd") or 0)
        except (TypeError, ValueError):
            cost = 0.0
        return {"state": state, "why": why, "text": rec.get("text") or "", "cost": cost,
                "opened": list((rec.get("record") or {}).get("commands") or []), "seconds": round(time.monotonic() - t0, 1)}

    try:
        c = ops_judge.council(o)
    except o.Refused as e:
        return out("held", str(e))
    base, head, bad = merge_base(o, slug, pr)
    if bad:
        return out(*bad)
    with tempfile.TemporaryDirectory(prefix="pr-read-") as repo:
        bad = fetch(o, slug, (base, head), repo)
        if bad:
            return out(*bad)
        rec = turn(o, c, row, cfg, repo, [("base", "base", base), ("tip", "head", head)],
                   [str(o.common.PROJECTS / key)] if key else [], prompt, timeout)
    if c.STOP["sig"] is not None:
        # council's handler ended the turn and left this process to end itself: nothing recorded, so the next pass reads
        # the pull request again
        sys.exit(128 + c.STOP["sig"])
    state = rec.get("state")
    return out(state if state in ("ok", "held") else "failed", rec.get("why") or "", rec)
