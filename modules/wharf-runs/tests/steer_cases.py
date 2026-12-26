#!/usr/bin/env python3
"""work-sizing S4 (R6): the builder draw stops applying a draining plan's vendor multiplier and keeps routing by tier
word. Regardless of `drain-copy.json` or `lighthouse/drain`, the draw rolls the owner's odds (and tier-word SIZE_ODDS)
unchanged, writes no `steer` row and stamps no `steer` field at fire; `buildercoin.py steer` reports `off`.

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

print("work-sizing S4 (R6): buildercoin ignores draining-plan vendor multipliers and routes by tier word")

# the helper remains available for compatibility, while steer_weights() is permanently off under R6
w = c.steered((1, 1, 0, 1, 1, 1, 1, 1, 1, 1), {"codex": 4.0, "claude": 0.25})
ok(w == (25, 25, 0, 400, 400, 100, 100, 100, 100, 25), "steered helper intact: %s" % (w,))
ok(c.steered((0, 2, 0, 0, 1, 0, 0, 0, 0, 0), {"codex": 4.0})[3] == 0, "  zero owner weight stays 0")

# steer_copy parser still rejects bad copies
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
ok(got == {"antigravity": 2.0}, "steer_copy filters expired/out-of-bounds entries: %s" % got)


def draw_rolled(brief_class=""):
    """_draw's rolled weights (coin_of stood in), with the window, the fence and the odds stood in too."""
    seen = []
    c.coin_of = lambda r, weights=None: (seen.append(weights), next(i for i, w in enumerate(weights) if w))[1]
    word, why = c._draw(str(T), brief_class=brief_class)
    return (seen[0] if seen else None), word, why


real_coin_of = c.coin_of
c.rotation_window = lambda today=None: (datetime.date.today() + datetime.timedelta(days=5), "rotation on")
c.rotation_gate = lambda primary: (None, {})
c._read_odds = lambda key=None, default=None: (c.ODDS_DEFAULT, "default", "default odds")
base = c.road_weights(c.ODDS_DEFAULT, True)

# Under R6, every lighthouse/drain mode (on, advise, off, unreadable, absent) rolls identical unsteered odds
copy(W)
for word_, label in (("on", "mode=on"), ("advise", "mode=advise"), ("off", "mode=off"),
                     (None, "unreadable lighthouse/drain")):
    DRAIN.unlink(missing_ok=True)
    mode_tool(word_)
    fresh()
    rolled, _, why = draw_rolled()
    ok(rolled == base and "steer" not in why and not steer_rows(),
       "%s: owner's odds roll unsteered, no steer note or log row" % label)
    out = io.StringIO()
    with redirect_stdout(out):
        rc = c.main(["steer"])
    st = json.loads(out.getvalue())
    ok(rc == 0 and st["mode"] == "off" and st["weights"] == {},
       "  buildercoin.py steer reports off under %s" % label)

# Even with no BUILDERCOIN_ACCOUNT override and a live drain plan, draw stays unsteered
os.environ.pop("BUILDERCOIN_ACCOUNT", None)
DRAIN.unlink(missing_ok=True)
fresh()
rolled, _, why = draw_rolled()
ok(c.steer_weights()[1] == "off" and rolled == base and not steer_rows(),
   "default drain-mode with fresh plan: R6 keeps steer off and rolls unsteered odds")

# Routing by tier word stays intact and identical across draining plans
for cls in ("gpt-big", "gpt-mid"):
    want_w = c.road_weights(c.sized_weights(c.ODDS_DEFAULT, cls), True)
    DRAIN.unlink(missing_ok=True)
    mode_tool("on")
    fresh()
    rolled_on, _, _ = draw_rolled(cls)
    COPY.unlink(missing_ok=True)
    fresh()
    rolled_none, _, _ = draw_rolled(cls)
    copy(W)
    ok(rolled_on == want_w and rolled_none == want_w,
       "tier word %s keeps identical sized weights with or without draining plan" % cls)

# A confidential scope still keeps vendor arms at 0
copy(W)
mode_tool("on")
fresh()
DRAIN.unlink(missing_ok=True)
c.rotation_gate = lambda primary: (None, {"confidential": True})
rolled, _, why = draw_rolled()
conf = tuple(w if a[3] == "claude" else 0 for w, a in zip(base, c.ARMS))
ok(rolled == conf and "steer" not in why and not steer_rows(),
   "confidential scope: vendor arms stay 0, no steer note or row")
c.rotation_gate = lambda primary: (None, {})

# Principal workers read their own 1:1 weights alone, a draining plan published or not.
fresh()
DRAIN.unlink(missing_ok=True)
before_read_odds = c._read_odds
c._read_odds = lambda key=None, default=None: ((default, "principal default", "principal odds")
                                             if key == c.SIZE_KEYS[c.PRINCIPAL_CLASS] else before_read_odds(key, default))
rolled, word, why = draw_rolled(c.PRINCIPAL_CLASS)
ok(rolled == c.size_default(c.PRINCIPAL_CLASS), "principal-worker: a draining plan keeps the independent 1:1 weights")
ok("steer" not in why and not steer_rows(), "  no steer in the principal draw's line or log")
out = io.StringIO()
with redirect_stdout(out):
    rc = c.main(["arm", "neon-xhigh:10:%s:0" % (datetime.date.today() + datetime.timedelta(days=5)),
                 "--repo", str(T), "--brief-class", c.PRINCIPAL_CLASS])
ok(rc == 0 and "steer" not in json.loads(out.getvalue().split(" ", 3)[3]),
   "  the principal arm's fire record carries no vendor steering")
c._read_odds = before_read_odds

c.coin_of = real_coin_of

# At fire: arm --repo stamps no `steer` key regardless of drain-copy or brief_class
until = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
for cls in ("", "gpt-big", "gpt-mid"):
    mode_tool("on")
    fresh()
    out = io.StringIO()
    with redirect_stdout(out):
        rc = c.main(["arm", "gpt-big:3:%s:0" % until, "--repo", str(T)] + (["--brief-class", cls] if cls else []))
    rec = json.loads(out.getvalue().split(" ", 3)[3])
    ok(rc == 0 and "steer" not in rec,
       "arm --repo (%s): no steer field stamped under R6" % (cls or "unsized"))

print("steer_cases: %s" % ("all passed" if not fails else "%d failed" % len(fails)))
sys.exit(1 if fails else 0)
