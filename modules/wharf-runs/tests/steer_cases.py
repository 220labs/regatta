#!/usr/bin/env python3
"""account-drain S5's steer (docs/account-drain-2026-11-25.md, "The walk, the steer and the backlog seam"): buildercoin
multiplies the owner's odds by the desk's published weight per vendor under lighthouse/drain `mode=on`, logs what it
would apply under `advise`, and weighs every vendor 1 under `off`, with no copy, a torn, stale or ahead copy, or an entry
past its reset; an owner's 0 stays 0; the fire path reads the weight into the record's arm.

Run by test_builder_coin.sh inside its scratch HOME and config dir:
    python3 steer_cases.py BIN T
Every name is synthetic. It writes only under T (the log dir's copy and drain.jsonl, the stand-in account)."""
import datetime
import io
import json
import os
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path

B, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, B)
import buildercoin as c  # noqa: E402

LOG = Path(c.common.LOG_DIR)
assert str(LOG.resolve()).startswith(str(T.resolve()) + os.sep), "the log dir is outside T: %s" % LOG
COPY, DRAIN = LOG / c.STEER_COPY, LOG / "drain.jsonl"
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def mode_tool(word):
    """A stand-in for account's drain-mode: prints WORD (or fails with exit 2 for None)."""
    p = T / "steer-account"
    body = "import sys\nprint(%r)\n" % ("mode=" + word) if word else "import sys\nprint('bad line', file=sys.stderr)\nsys.exit(2)\n"
    p.write_text(body)
    os.environ["BUILDERCOIN_ACCOUNT"] = str(p)
    os.environ["STEER_CALLS"] = ""


def copy(vendors, at=None, torn=None, raw=None):
    LOG.mkdir(parents=True, exist_ok=True)
    now = time.time()
    plan = {"v": 1, "at": int(now if at is None else at), "by": "desk", "accounts": {}, "vendors": vendors}
    COPY.write_text(raw if raw is not None else json.dumps({"drain": plan, "sha": "x", "torn": torn, "copied": int(now)}))


def fresh():
    c._STEER.clear()


def steer_rows():
    if not DRAIN.is_file():
        return []
    return [r for r in (json.loads(l) for l in DRAIN.read_text().splitlines() if l.strip()) if r.get("kind") == "steer"]


later = int(time.time()) + 3 * 86400
W = {"codex": {"weight": 4, "needed": 2.0, "achieved": 0.5, "logins": ["acct-c"], "resets": later},
     "claude": {"weight": 0.25, "needed": 0.1, "achieved": 3.0, "logins": ["acct-a"], "resets": later}}

print("account-drain S5: the steer in buildercoin's draw")

# the pure multiplier: every arm ×100, a vendor's by its weight, an owner's 0 stays 0
w = c.steered((1, 1, 0, 1, 1, 1, 1, 1, 1, 1), {"codex": 4.0, "claude": 0.25})
ok(w == (25, 25, 0, 400, 400, 100, 100, 100, 100, 25), "steered: Codex ×4, Claude ×¼, Antigravity ×1, every arm scaled by 100: %s" % (w,))
ok(c.steered((0, 2, 0, 0, 1, 0, 0, 0, 0, 0), {"codex": 4.0})[3] == 0, "  an arm the owner weighs 0 stays 0 under any weight")

# the copy: each way it does not read weighs every vendor 1
for name, kw, want in (("no copy", None, "no copy"),
                       ("a torn copy", {"vendors": W, "torn": "the plan does not read"}, "torn"),
                       ("a plan three hours old", {"vendors": W, "at": time.time() - 3 * 3600}, "min old"),
                       ("a plan stamped an hour ahead", {"vendors": W, "at": time.time() + 3600}, "ahead"),
                       ("a copy that is no JSON", {"vendors": W, "raw": "{"}, "does not read")):
    if kw is None:
        COPY.unlink(missing_ok=True)
    else:
        copy(**kw)
    got, why = c.steer_copy()
    ok(got == {} and want in why, "%s steers nothing (%s)" % (name, why))
copy({"codex": dict(W["codex"], resets=int(time.time()) - 60), "claude": dict(W["claude"], weight=9),
      "antigravity": dict(W["codex"], weight=2)})
got, _ = c.steer_copy()
ok(got == {"antigravity": 2.0}, "an entry past its reset or a weight outside ¼ to 4 is left out (×1): %s" % got)

# the mode: only `on` applies; `off`, or a line that does not read, weighs 1; the mode is asked only where a weight stands
calls = []


def draw_rolled():
    """_draw's rolled weights (coin_of stood in), with the window, the fence and the odds stood in too: no config write."""
    seen = []
    c.coin_of = lambda r, weights=None: (seen.append(weights), 0)[1]
    word, why = c._draw(str(T), brief_class="")
    return (seen[0] if seen else None), word, why


real_coin_of = c.coin_of
c.rotation_window = lambda today=None: (datetime.date.today() + datetime.timedelta(days=5), "rotation on")
c.rotation_gate = lambda primary: (None, {})
c._read_odds = lambda key=None, default=None: (c.ODDS_DEFAULT, "default", "default odds")
base = c.road_weights(c.ODDS_DEFAULT, True)

copy(W)
DRAIN.unlink(missing_ok=True)
mode_tool("on")
fresh()
rolled, word, why = draw_rolled()
ok(rolled == c.steered(base, {"codex": 4.0, "claude": 0.25}), "mode=on: the draw rolls the owner's odds × the published weights")
ok("steer applied: claude×0.25 codex×4" in why, "  the draw's line says so (%s)" % why.split("; ")[-2:])
rows = steer_rows()
ok(len(rows) == 1 and rows[0]["applied"] is True and rows[0]["weights"] == {"claude": 0.25, "codex": 4}
   and "repo" not in rows[0], "  one `steer` row, applied, naming no repo")
fresh()
draw_rolled()
ok(len(steer_rows()) == 1, "  a second draw within the gap writes no second row")

DRAIN.unlink(missing_ok=True)
mode_tool("advise")
fresh()
rolled, word, why = draw_rolled()
ok(rolled == base, "mode=advise: the owner's odds roll, unweighted")
ok("steer advise, not applied: claude×0.25 codex×4" in why, "  the draw's line names the weights it would apply")
rows = steer_rows()
ok(len(rows) == 1 and rows[0]["applied"] is False and rows[0]["mode"] == "advise", "  and logs them once as advise")

for word_, label in (("off", "mode=off"), (None, "a lighthouse/drain line that does not read")):
    DRAIN.unlink(missing_ok=True)
    mode_tool(word_)
    fresh()
    rolled, _, why = draw_rolled()
    ok(rolled == base and "steer" not in why and not steer_rows(), "%s: every vendor 1, nothing logged" % label)

# the real reader: lighthouse's account drain-mode, no line here, reads the shipped `on`
os.environ.pop("BUILDERCOIN_ACCOUNT", None)
DRAIN.unlink(missing_ok=True)
fresh()
rolled, _, why = draw_rolled()
ok(c._STEER[0][1] == "on" and rolled == c.steered(base, {"codex": 4.0, "claude": 0.25}), "account's own drain-mode, no lighthouse/drain line: on, the published weights applied (%s)" % c._STEER[0][1])

COPY.unlink(missing_ok=True)
mode_tool("on")
os.environ["BUILDERCOIN_ACCOUNT"] = str(T / "no-such-account")   # a host with no plan never asks the mode
fresh()
rolled, _, why = draw_rolled()
ok(rolled == base and c._STEER[0][1] == "off", "no plan here: the owner's odds, and no account call")

# a confidential scope's vendor arms stay 0 under any weight
copy(W)
mode_tool("on")
fresh()
DRAIN.unlink(missing_ok=True)
c.rotation_gate = lambda primary: (None, {"confidential": True})
rolled, _, why = draw_rolled()
conf = tuple(w if a[3] == "claude" else 0 for w, a in zip(base, c.ARMS))
ok(rolled == conf, "a confidential scope: its vendor arms 0 under any weight, its Claude arms' odds unmoved")
ok("steer" not in why and not steer_rows(), "  a weight that moves no arm's odds is neither said nor logged")
c.rotation_gate = lambda primary: (None, {})

# a kept step rolls nothing: the steer is not logged for it
fresh()
real_kept = c.kept_step
c.kept_step = lambda *a, **k: ("sonnet-high:1:2099-01-01:0", "kept:s-a", "; kept")
word, why = c._draw(str(T), brief_class="", branch="claude/laptop/2026-12-05-kept")
ok(word == ("sonnet-high:1:2099-01-01:0", "kept:s-a") and not steer_rows(), "a kept step: its arm, and no steer row (no roll was made)")
c.kept_step = real_kept

# a forced coin rolls nothing either: neither said nor logged
fresh()
DRAIN.unlink(missing_ok=True)
os.environ["DISPATCH_COIN"] = "3"
rolled, word, why = draw_rolled()
os.environ.pop("DISPATCH_COIN")
ok(":3:" in word[0] and word[0].endswith(":1") and "steer" not in why and not steer_rows(),   # its fallback where no builder host
   "a forced coin: its arm, no steer in the line and no steer row (%s)" % why.split("; ")[-1])
c.coin_of = real_coin_of

# where it fires: the record's arm carries the weight read there
fresh()
out = io.StringIO()
with redirect_stdout(out):
    rc = c.main(["arm", "gpt-big:3:%s:0" % (datetime.date.today() + datetime.timedelta(days=5)), "--repo", str(T)])
rec = json.loads(out.getvalue().split(" ", 3)[3])
ok(rc == 0 and rec.get("steer") == {"mode": "on", "weight": 4.0}, "arm --repo at fire: the record's arm says the weight in force (%s)" % rec.get("steer"))
mode_tool("off")
fresh()
out = io.StringIO()
with redirect_stdout(out):
    c.main(["arm", "gpt-big:3:%s:0" % (datetime.date.today() + datetime.timedelta(days=5)), "--repo", str(T)])
ok("steer" not in json.loads(out.getvalue().split(" ", 3)[3]), "  mode=off: no steer in the record")
mode_tool("on")
fresh()
out = io.StringIO()
with redirect_stdout(out):
    c.main(["arm", "gpt-big:3:%s:1" % (datetime.date.today() + datetime.timedelta(days=5)), "--repo", str(T)])
ok("steer" not in json.loads(out.getvalue().split(" ", 3)[3]), "  a forced coin's word: no steer in the record (no roll it weighed)")

# a sized brief's word is judged on its sized weights at fire, as its draw rolled them: a size that weighs only one
# vendor's arms gave the draw nothing to steer, so the record says none (S5's build review, the fix round's round 2)
real_size_odds = c.size_odds
c.size_odds = lambda size: (tuple(1 if x[3] == "codex" else 0 for x in c.ARMS), "fixture: the size weighs codex alone")
for cls, steered in (("gpt-big", False), ("", True)):
    fresh()
    out = io.StringIO()
    with redirect_stdout(out):
        c.main(["arm", "gpt-big:3:%s:0" % (datetime.date.today() + datetime.timedelta(days=5)), "--repo", str(T)]
               + (["--brief-class", cls] if cls else []))
    got = "steer" in json.loads(out.getvalue().split(" ", 3)[3])
    ok(got == steered, "  %s: %s" % (("a %s brief whose size weighs codex alone" % cls) if cls else "no class (unsized odds)",
                                     "a steer in the record" if steered else "no steer in the record (its roll had one vendor)"))
c.size_odds = real_size_odds

print("steer_cases: %s" % ("all passed" if not fails else "%d failed" % len(fails)))
sys.exit(1 if fails else 0)
