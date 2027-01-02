#!/usr/bin/env python3
"""A stand-in for the verbs the Engine room's executor runs (engine-room S5), one file linked under each name:
dispatch, dispatch-queue, dispatch-rc, limit and ssh. Each call is a line in $ACT_LOG ({tool, args, unattended} and any actor), and
each answers as the real verb does for the arguments it validates, its exit by $ACT_MODE (a file holding one word):

  dispatch --kick QID                    its JSON line with `kicked`, 0 (mode `nopeer` none; `kickoff` and `nohome` a
                                         plain line, 0); a QID that is not fleet:… is refused, 2 (cmd_kick's own check)
  dispatch-queue cancel QID              0; mode `gone` 3 (nothing cancelled); `outbox` 4; `torn` 4; an unattended caller 2
  dispatch-queue repin QID HOST|any      0; an unattended caller 2 (S4's repin refuses one, in the cap's waiting words)
  dispatch-rc settle --stale             `settled …`, 0
  limit get KEY --on HOST                its line, the value $ACT_LIVE (mode `unreached`: `?`)
  limit set KEY VALUE (--on H|--all) --why TEXT   0; mode `refuse` 2; `partial` 3 (an unreached host, then a note); unattended 2
  ssh … ALIAS CMD                        mode `noroad` 255, else `settled …` 0
"""
import json
import os
import sys

tool = os.path.basename(sys.argv[0])
args = sys.argv[1:]
MARKS = ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED")
unattended = any(os.environ.get(n) for n in MARKS)
mode = ""
if os.environ.get("ACT_MODE"):
    try:
        mode = open(os.environ["ACT_MODE"]).read().strip()
    except OSError:
        pass
with open(os.environ["ACT_LOG"], "a") as f:
    f.write(json.dumps(dict({"tool": tool, "args": args, "unattended": unattended},
                            **({"actor": os.environ["REGATTA_QUEUE_ACTOR"]} if os.environ.get("REGATTA_QUEUE_ACTOR") else {}))) + "\n")


def out(text, rc=0, err=False):
    print(text, file=sys.stderr if err else sys.stdout)
    sys.exit(rc)


if tool == "dispatch":
    if args[:1] != ["--kick"] or len(args) != 2:
        out("dispatch: usage", 2, True)
    if not args[1].startswith("fleet:"):
        out("dispatch --kick: %s is a node-local entry; a node's queue never kicks out" % args[1], 2, True)
    if mode == "kickoff":
        out("kick: off — no wharf-runs/kick-roads here")
    if mode == "nohome":
        out("dispatch: --kick: no queue home here", 0, True)
    # kicklib.kick's {peer: the road that took it, or None}
    kicked = {} if mode == "nopeer" else {"node-2": None, "node-3": None} if mode == "noroads" else {"node-2": "ssh", "node-3": "sheep"}
    out(json.dumps({"qid": args[1], "kid": "abcd1234", "full": ["node-1"], "kicked": kicked}, sort_keys=True))
if tool == "dispatch-queue":
    verb = args[0] if args else ""
    if verb == "cancel" and len(args) == 2:
        if unattended:
            out("dispatch-queue: the next step waits for a run to end — cancel refused to an unattended caller", 2, True)
        if mode == "gone":
            out("dispatch-queue cancel: %s is gone (it moved, or its run started); nothing cancelled" % args[1], 3, True)
        if mode == "outbox":
            out("dispatch-queue cancel: the home did not answer; the cancel waits in the outbox", 4, True)
        if mode == "torn":
            out("dispatch-queue: the queue is unreadable (a torn ref); nothing done", 4, True)
        out("cancelled %s" % args[1])
    if verb == "repin" and len(args) in (3, 5):
        if len(args) == 5 and args[3] != "--why":
            out("dispatch-queue: usage", 2, True)
        if unattended:
            out("dispatch-queue: the next step waits for a run to end — repin refused to an unattended caller", 2, True)
        out("repinned %s to %s" % (args[1], args[2]))
    out("dispatch-queue: usage", 2, True)
if tool == "dispatch-rc":
    if args != ["settle", "--stale"]:
        out("dispatch-rc: usage", 2, True)
    if mode == "hang":   # a verb past its bound, its grandchild about to write: the kill must take the whole group
        import subprocess as sp
        sp.Popen(["sh", "-c", "sleep 2; touch \"$ACT_LOG.mark\""])
        import time as tm
        tm.sleep(30)
    if mode == "settlepartial":   # dispatch-rc's exit 3: some records not written, after others were ended
        out("2 stale peer record(s) ended, 0 kept, 1 not written", 3)
    if mode == "settlenone":
        out("0 stale peer record(s) ended, 0 kept, 1 not written", 3)
    out("settled 3 stale records (older than 24 h)")
if tool == "limit":
    if args[:1] == ["get"] and len(args) == 4 and args[2] == "--on":
        print("regatta limit: limits.jsonl on far-host not read (no road from here: a change made there is unseen)", file=sys.stderr)
        if mode == "unreached":   # the row's own reason in its where column; the fleet's notes on stderr name other hosts
            out("%s  %s  ?   could not reach %s: ssh exit 255 · last: none on record" % (args[1], args[3], args[3]))
        live = os.environ.get("ACT_LIVE", "3")
        where = os.environ.get("ACT_WHERE", "live")
        if args[1] == "wharf-runs/load-margin":   # berth's other load key, for load-max's log-only rule
            live, where = os.environ.get("ACT_MARGIN", "0.5"), os.environ.get("ACT_MARGIN_WHERE", "live")
        if mode == "readfail":   # get can keep the file's value while the host's reader fails (show() in limit)
            out("%s  %s  %s   live; its reader could not tell · last: none on record" % (args[1], args[3], live), 3)
        if mode == "readunanswered":   # show() catches reads()'s OSError without making cmd_list() fail
            out("%s  %s  %s   live; not read back (host reader did not answer) · last: none on record" % (args[1], args[3], live))
        out("%s  %s  %s   %s · last: 2 h ago by host-z, session 01234567, 2 → 3, \"from the board\"" % (args[1], args[3], live, where))
    if args[:1] == ["set"] and "--why" in args and ("--all" in args or "--on" in args):
        if unattended:
            out("regatta limit: set refused: an unattended caller (a dispatched run)", 2, True)
        if "--all" in args:   # hosts_of's header, first on stderr whenever a known host has no road
            print("regatta limit: --all is node-1, node-2; no road to node-1-codex (regatta/fleet-ssh names none)", file=sys.stderr)
        if mode == "unconfirmed":   # one host: written, its reader reads another value
            print("set %s on %s: %s:4" % (args[1], args[args.index("--on") + 1], args[args.index("--on") + 1]))
            out("regatta limit: %s written, but its reader reads 3, not 4 (DISPATCH_MAX_RUNS?)" % args[args.index("--on") + 1], 3, True)
        if mode == "refuse":
            out("regatta limit: refused: node-1's run-cap changed 2 h ago from another session (3 → 2, \"held at /srv/x/notes\"); --over to stand over it", 2, True)
        if mode == "allunconfirmed":
            print("set %s on node-1: %s" % (args[1], args[2]))
            out("regatta limit: %s on node-1: written, but its reader could not tell" % args[1], 3, True)
        if mode in ("partial", "allfailed"):
            if mode == "partial" and "--all" in args:
                print("set %s on node-1: %s" % (args[1], args[2]))
            # apply()'s unreached host, then a login key's closing note: the note is no reason
            print("regatta limit: could not reach node-9 (ssh: exit 255); its value is unchanged", file=sys.stderr)
            out("regatta limit: a login's line stands over its registry row's week ceiling on these hosts until `regatta limit unset`", 3, True)
        out("regatta limit: %s set on %s" % (args[1], args[args.index("--on") + 1] if "--on" in args else "every host"))
    out("regatta limit: usage", 2, True)
if tool == "ssh":
    if mode == "noroad":
        out("ssh: connect to host node2-alias port 22: Connection refused", 255, True)
    out("settled 1 stale record (older than 24 h)")
out("stub: unknown tool %s" % tool, 2, True)
