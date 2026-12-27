#!/usr/bin/env python3
"""The builder rotation: dispatch's coin for a build on it, specced or plain Opus (S6 of docs/self-tuning-2026-10-26.md, D2-A).

The finisher rotation's shape (autofinish-run's header), for builders. While the config key
`wharf-runs/builder-rotation` says `until YYYY-MM-DD` and that day has not passed, a run whose brief is
specced — its `Tier:` line names `worker` (and no other model) or Sonnet alone; a blueprint step's `tier: worker`
counts only through the brief's line, and `wharf check` warns when they differ — or plain Opus — the line names
Opus alone, no tier word and no effort but `high`, the rules' default written out (the owner, 2026-11-03) — and
no principal or other tier (a sized brief, `sr-worker` included, draws as below), and that no `--model` or `--effort` was given for, draws its
builder once, when dispatch enqueues or schedules it, by the odds the fleet limit `wharf-runs/builder-odds` gives
(`opus-high=1,sonnet-high=1,argon-high=0,gpt-big=1,gpt-mid=1,carbon-high=1,neon-high=1,hydrogen-high=1,hydrogen-xhigh=1,opus-xhigh=1,neon-xhigh=1` by default — Opus, Sonnet, Gemini 4 Argon,
Codex's gpt-6.1-sol at `xhigh` (gpt-big, the Opus mirror) and `high` (gpt-mid, the Sonnet one), Gemini 4 Carbon at `high`,
Gemini 4 Neon and Hydrogen at `high` (appended by google-models S3, so a value written before them reads them 0;
Hydrogen 1 in Argon's place by its D1-B, live on 2026-11-22 and the default since; Neon 1 by the owner's 2026-11-23 odds)
Gemini 4 Hydrogen at `xhigh` (gemini-4-hydrogen-xhigh, appended by hydrogen-xhigh) and Opus at `xhigh` (`opus`
on the Claude road, appended by opus-xhigh), and Gemini 4 Neon at `xhigh` (appended last by neon-xhigh), 1:1:0:1:1:1:1:1:1:1:1 — the owner,
2026-11-14: "same odds for claude, codex, and agy - 2 models each", and 2026-11-20: "fix all the
limits to be the same", the default every host reads; 1:1:0:1:1:1:0:1 until 2026-11-23, 1:2:0:1:1:2 before, the owner's 2026-11-10 pick moving Argon's share to
Carbon; D2 of docs/argon-builder-arm-2026-11-03.md and S8's two Sol arms before it; 3 in 5 Sonnet from 2026-11-03 and 1 in 5
before, both without Argon), each Claude arm by its alias; a positional live value
(`0:0:0:1:1`, `1:1:1:1:1:1`, up to eleven places) reads ahead of a named base line, an arm it omits weighing 0; blueprintlib's `brief_rotates` says which class, and the row keeps it as `brief_class`. No key, a passed day or a
line that does not parse is today's dispatch, unchanged. The fence comes first, as the finisher's, one rule in the
core (`scope_rotates`): a repo any of whose scopes says `"rotation": false` (or a `rotation` that is not a bool), a
repo in no scope, or a registry that does not read or walk draws nothing. A confidential scope draws unless it opts
out so (the owner, 2026-11-04: one scope opts out, the others draw); its row says `scope` and `confidential: true`,
and its vendor arms weigh 0. A run that carries an origin marker draws nothing.

A sized brief — worker or Sonnet is mid, sr-worker or Opus big (`gpt_class`), Claude tier lines with reasons or an
explicit effort included — draws by its size's weight for each arm (`SIZE_ODDS`), multiplied into the odds
(`sized_weights`); an arm its size weighs 0 is never drawn for it (`sized_keeps`), and at fire only a Claude word is
dropped for its size (dispatch's arm_apply: a vendor word fires as drawn). At the default odds a worker brief draws Opus 1,
Sonnet 2, GPT big 1, GPT mid 2, Neon High 1, Hydrogen High 1 and Hydrogen xhigh 1, never Argon, Carbon, Opus xhigh or
Neon xhigh. An sr-worker brief draws Opus xhigh 1, Opus 3, GPT big 1, GPT mid 1, Carbon 1, Neon High 2 and Neon xhigh 1,
never Sonnet, Argon or Hydrogen (the owner, 2026-12-05: "sr worker should be neon high / neon xhigh, and worker brief
should be hydrogen high / hydrogen xhigh / neon high"). An unsized brief draws by builder-odds alone, so the appended
Neon xhigh 1 draws that arm too, although the owner named sr-worker. A `principal-worker` brief draws its own 1:1 class
(`principal-worker`, `wharf-runs/builder-odds-principal-worker`, `opus-xhigh=1,neon-xhigh=1` by default — the owner,
2026-12-05: "let's add neon xhigh as an alternative for this draw. 1:1 probability"), read alone rather than multiplied
into `builder-odds` (whose Claude-off live values weigh `opus-xhigh=0`), and its Neon fallback runs Opus xhigh
(`opus-xhigh:10:…`), never Opus high, without needing draw-override. `principal-architect` and every other principal line stay off the coin.
From 2026-11-16 a worker drew Opus 1, Sonnet 2, Argon 2, GPT big 1, GPT mid 2, Carbon 1 ("to see if the smaller builds
benefit from larger models") and an sr-worker Opus 4, Argon 1, GPT big 2, Carbon 2 ("1 argon for 2 carbons"; GPT
halved, "spending a bit more than we can"). From 2026-11-14 each vendor kept its whole share over its
arms of the size, a third each; before that a sized brief drew so only while both Claude weights were 0 (the owner,
2026-11-04) and any positive one sent sr-worker back to plain Opus, 7 of 8 builds on 2026-11-08. `principal-architect` and
every other class keep their Claude route; a vendor whose arms all weigh 0 (Codex off, 2026-11-07) leaves the brief to
the others, and with none left it draws nothing. A zero-weight arm is never drawn, even by DISPATCH_COIN.

An arm whose agent is no `claude` (Argon's, Carbon's, both Neons' and both Hydrogens' `antigravity`, agy-road's provider word; `codex`, S8's) runs only on a builder host, one whose
`wharf-runs/features` line names the agent's feature (`agy`, `codex`): the draw asks the hosts ref for a fresh row of such a host
that may take the repo (`dispatch-queue fresh`; a builder's row names the repos it may claim, `claims`), and dispatch adds
the feature to the run's --needs. With none, or with no
road for the agent in dispatch yet (ROADS: Codex's since S8, Antigravity's build loop is S4), it draws Opus in its place and says so: the word keeps
the coin drawn and names opus-high (`opus-high:2:…`), and the record and the row say `fallback`. The fire path asks the
road again and falls back the same way; the queue's sweep makes the same Opus word of a vendor entry no host claimed
within REDRAW_AGE (dispatch-queue's), under the owner's draw-override. Without it, a drawn vendor arm that did not start
its build in time is drawn again among the arms with room (dispatch-queue's no_room_redraw_op, `draw`'s ROOM).

The arm rides to the run as one word, DISPATCH_ARM=<name>:<coin>:<until>:<forced> (the queue entry's env,
the ssh line, the one-shot's plist), so both roads run the arm drawn once. Its grammar is WORD_GRAMMAR, here, and its
copies (dispatch's two tests, dispatch-queue's and helm's stalls_tick's ARM_WORD) are held to it, a case each. Where the
run fires, dispatch re-reads the brief and asks the key's window, the fence and the odds again, on that host (so every
host that claims runs needs the key): still on the coin, no flag given, the key on, the fence open and the drawn arm's
weight above 0, the arm decides the model and effort and goes into the
run record as `arm` ({name, model, effort, coin, until, forced, agent[, fallback]}) with `arm_source` (`coin`, or `pinned` for a
forced coin); and one row goes to <logs>/builder-rotation.jsonl beside finisher-rotation.jsonl, outside git (its
fenced copy on the hosts ref, below) — the fence asked again there, so a repo fenced meanwhile writes none. trim's collect
joins the rows by session; run_vendor writes a vendor run's row at its end, with its conversation, cost,
turns, rounds, outcome, ended, last answer and `stopped` (a stop by a person, the queue or a signal: no arm's failure). DISPATCH_COIN=0..10 forces the coin (the tests), and the row says `forced`;
DISPATCH_COIN_ROADS (the tests' too, dispatch hands it to the draw alone) names agents the draw may treat as having a road.

A visible run's row is written once its start is known (coin-fixes, 2026-11-05: agy-road drew Sonnet four times in 30
min on two nodes, each run sat at Claude Code's first-run theme picker until "never busy in 300 s", and each wrote a row
as if it ran). Of the two ways the owner named, a follow-up row by session or the row written once busy, this takes the
second: a reader never joins a pair, and a host that dies before the outcome leaves no row, never one that says a run
ran. dispatch-rc's watcher writes it (coin_row, from the record's `arm`, `arm_brief` and `arm_step`) when the run turns
busy — `never_started: false` — or at its never-started end, the start wait passed or claude gone first with no answer
in its transcript — `never_started: true`, a row trim drops from every tally and no step keeps. A headless run (`claude
-p`) has no start to watch: its row is written at its start, `never_started` null, read as started; so is a row from
before this rule. A vendor run's end row (run_vendor's, written only after a turn) says `never_started: false`.

The steer (account-drain S5, retired from the draw by work-sizing S4, R6): the owner's standing rule (2026-11-21) is
that the week's budget never changes how a task is done — room decides only when and where a run goes. The builder draw
therefore never applies a draining plan's vendor multiplier (it always rolls the owner's odds and tier-word `SIZE_ODDS`),
writes no `steer` row and stamps no `steer` field on `arm --repo`; `steer_weights()` and `buildercoin.py steer` report
`off` with empty weights so callers (including backlog slack reads) match the unsteered draw.

One arm per step (coin-fixes, the owner's case: agy-own-user drew Sonnet, ended idle, and the step's next run drew Opus).
A step is a branch's run from its brief until a `--next` opens the next one; every other start of the branch — dispatch's
own retry, helm's, a requeue, a re-dispatch (the ask road's resume), another host's claim — runs the arm the step's first
started draw ran, never a fresh coin. The queue and the ssh and plist roads carry the word already; the draw (`--branch`)
reads the step's arm (step_of) from this host's rows and every other host's copy on the hosts ref (`dispatch-queue
rotation get`, FLEET_TIMEOUT; a ref that does not answer leaves the last fetch, then this host's rows, to decide, said):
newest first, the first row whose run started; a never-started row is passed over, so a draw that never started does not
stick, bar a --next's (`step: new`), which ends the walk. The kept word is the step's arm under its coin, its `until` the
window's end now; the step's word rides beside it as DISPATCH_ARM_STEP (STEP_GRAMMAR: `kept:<the first session>`) on
every road the word takes, into the record and the row (`kept_from`, `step: kept`). The odds still stop a kept arm: a
weight of 0 for it now in the odds the draw reads (a sized brief's weights included, the built-in default's 0 too: a
rule of its own, stricter than `arm --repo`'s at the fire, which keeps a carried word the default weighs 0) draws a
fresh coin (`redrawn:odds0`, the row's `kept_why`); a kept vendor arm with no fresh builder host waits for one as a drawn one does (or
runs as its Opus fallback under the owner's draw-override), kept still; a confidential scope never keeps a vendor arm
(`redrawn:confidential`) and reads its own host's rows alone; nor does a guarded repo (vendor_wall), under that same
word, so no reader's grammar changes. `--fresh` (a --next, or helm's start of the next step)
draws its own coin (`new`). A word carried without a step (helm's retry, a requeue op, an entry from older code) is
judged at its row: kept when the step's arm here (this host's rows, the hosts ref's last fetch) is it.

A bug fix (autofinish's fix_branch: a branch whose topic begins `bl-bug-`, the rule its size cap holds it by) draws by
the fleet limit FIX_KEY (`wharf-runs/builder-odds-fix`) alone where it is set, in place of builder-odds and of the size
key, neither multiplied in (fix-odds S1; the owner, 2026-12-22: "you can start drawing which model to send fixes to …
would be great to get some statistics on which models bugfix better"). Unset (`none`) or unread, a fix draws as every
build does. Every reader judges its word by the same weights (fix_weights, judged_odds): the draw, `arm --repo` and
`keeps` at fire (dispatch passes --branch), the queue's redraw and its sweep, and helm's backlog starter. Each row says
`fix` and `issue`, the fix's issue number.

The hosts ref (refs/regatta/hosts, dispatch-queue's) carries each host's builder rows as rotation/<host>.json beside
hosts/, put at each row (publish, detached; BUILDERCOIN_PUBLISH=off|wait for the tests) and by the sweep at most hourly:
shippable() makes the copy, one registry read for every row, the rows of the last SHIP_DAYS a step's lookup reads
only (step_rows: a branch's newest started row and any newer) and each arm's row with the newest turn, for helm's
starved card, without its branch and session. A torn registry sends
nothing; a row whose repo the coins fence now stays, counted `unsafe`; a confidential scope's row stays, counted; an open
row goes with SHIP_KEYS alone (what step_of and that card read) — never its login, queue, topic or scope — its `primary` the
registry key, never a path. trim reads every host's rows by its own road (trimlib's builder_rows), not this copy.

    buildercoin.py draw REPO [--needs A,B] [--pin H] [--brief-class CLASS] [--origin MARK] [--branch B [--fresh]]
                                        # stdout: the word, or nothing, and on a second line its step's word when
                                        # it has one, `stranded` last where it fell back because no builder host
                                        # may claim REPO (alone, with no word, where a guarded REPO's odds weigh only
                                        # vendor arms); stderr: why (only with the key file there); a vendor arm's
                                        # builder host must meet the run's own needs and pin; --branch keeps the
                                        # step's arm, --fresh (a --next) draws a new step's own
    buildercoin.py arm WORD [--repo R] [--brief-class C] [--branch B]  # stdout: "<model> <effort> <word> <record json>"; exit 1, why on stderr, for a
                                        # word that does not read; with R, 1 and why on stdout: the key or registry unread
                                        # (on a builder row: 5 for its own copy that does not read, 4 for a malformed
                                        # value the owner wrote); exit 3 with R:
                                        # the key ended or absent, R fenced by its scope; exit 4 with R: the owner's
                                        # weight of 0, or on a builder row (its keys copies) the key ended or absent, a
                                        # weight of 0 or a firm fence; with R, a word whose window ended is re-dated, and
                                        # a vendor arm with no road here is its Opus word; B a bug fix's branch:
                                        # judged by FIX_KEY's weights where that key is set (fix_weights)
    buildercoin.py row WORD --repo R --branch B --topic T --session S [--account A] [--queue Q] [--brief CLASS]
                       [--started 1|0] [--step STEP]   # the watcher's: 1 busy, 0 never started; none: not known
    buildercoin.py step REPO BRANCH [--local]   # stdout: {step, why}: the step's arm the draw would keep
    buildercoin.py shippable            # stdout: this host's rows as the hosts ref may carry them; exit 3 none may leave
    buildercoin.py step-grammar         # stdout: STEP_GRAMMAR
    buildercoin.py specced             # stdin: a brief; exit 0 when specced, 1 when not
    buildercoin.py rotates              # stdin: a brief; stdout: specced or plain, exit 0; nothing, exit 1
    buildercoin.py need WORD            # stdout: the feature the word's arm needs of a host (`agy`), or nothing
    buildercoin.py provider NAME        # validate a final build provider's shape; exit 4 when off
    buildercoin.py fallback WORD [--brief-class C]  # stdout: the Opus word in a vendor arm's place (opus-xhigh for principal-worker), or the word as given
    buildercoin.py odds [--size gpt-big|gpt-mid|principal-worker | --fix]   # stdout: the limit's odds as the draw reads them (`regatta limit`'s trial read); exit 2 refused;
                                        # --fix: FIX_KEY's value in force, `none` where it is unset
    buildercoin.py grammar              # stdout: WORD_GRAMMAR, the one grammar of the word
    buildercoin.py override [--brief-class C]  # stdout: `claude` for principal-worker's fallback or the owner's draw-override, else `none`
    buildercoin.py steer                # stdout: {mode, weights, why}: the vendor weights a draw here would read (S5)

Exit 0, or 1 for a word or brief that does not read. `arm --repo` also exits 3 (ARM_DEAD) and 4
(ARM_OWED), which dispatch's arm_redraw reads, and on a builder row 5 (ARM_UNREAD), dispatch's host
road. A disabled build shape exits 4 on draw or need, and 6 (ARM_OFF) on `arm`: dispatch refuses that draw or carried word
rather than starting its default builder. Other non-zero exits keep their existing no-arm or "could
not tell" handling.
"""
import argparse
import contextlib
import datetime
import fcntl
import json
import os
import random
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
sys.path.insert(0, HERE)
import core_path  # noqa: E402 — the regatta core (C2); none: one line, exit 2
core_path.require()
import common  # noqa: E402

LOGS = os.path.join(os.path.expanduser("~"), "Library", "Logs", "claude-weekly")
ROTATION_KEY = "wharf-runs/builder-rotation"
# Immutable arm/provider identities in coin order. Slots 1/2 are reserved: arm_of reads model/effort
# from vendor.build. Keep provider at slot 3 for the queue and helm's odds readers.
ARMS = (("opus-high", None, None, "claude"),
        ("sonnet-high", None, None, "claude"),
        ("argon-high", None, None, "antigravity"),
        ("gpt-big", None, None, "codex"),
        ("gpt-mid", None, None, "codex"),
        ("carbon-high", None, None, "antigravity"),
        ("neon-high", None, None, "antigravity"),
        ("hydrogen-high", None, None, "antigravity"),
        ("hydrogen-xhigh", None, None, "antigravity"),
        ("opus-xhigh", None, None, "claude"),
        ("neon-xhigh", None, None, "antigravity"))
_ROLE_GATE = []


def role_gate():
    """Load the shared gate lazily; reading a coin's grammar needs no model table."""
    if not _ROLE_GATE:
        path = common.tool("gate")
        if not path:
            raise RuntimeError("gate is absent")
        _ROLE_GATE.append(common.load_source("builder_role_gate", str(path)))
    return _ROLE_GATE[0]


def build_weights(weights):
    """Disabled build providers never enter a draw or keep a step's arm."""
    gate = role_gate()
    row = gate.role_row("vendor.build", table=gate.module_table("wharf-runs", Path(HERE).parent))
    shapes = row["shapes"] if row.get("provider") != "off" else {}
    active = tuple(w if shapes.get(arm[3], "off") != "off" else 0 for arm, w in zip(ARMS, weights))
    if any(weights) and not any(active) and shapes.get("claude", "off") == "off":
        # nothing weighed can run and today's builder (Claude) is off too; with Claude on, the roll is off and it runs
        raise gate.GateOff("vendor.build: every weighted build provider is off")
    return active


# the feature a builder host's `wharf-runs/features` line names for an agent: what the run's --needs asks of a host
AGENT_NEED = {"antigravity": "agy", "codex": "codex"}
# the agents dispatch's fire path runs: Codex's since S8 (run_vendor); any other vendor arm weighs 0 at the draw until
# its road lands (Antigravity's build loop, S4 of docs/argon-builder-arm-2026-11-03.md; road_weights), and a carried
# word of it fires as its Opus fallback
ROADS = ("claude", "codex", "antigravity")
# a fleet limit (wharf-runs' limits file): a whole weight per arm by its name, `opus-high=1,sonnet-high=1,argon-high=1,carbon-high=1`,
# an arm left out weighing 0. Positional live values read ahead of a named base.
# An arm added later reads 0 in a value written before it.
ODDS_KEY = "wharf-runs/builder-odds"
# A draw stands (the owner, 2026-11-11: "a draw should be respected by default, any overrides need to be made by lighthouse
# process, or initiated by me"): a vendor draw never becomes Claude by itself. `claude` here is the owner's own override,
# the old roads back (the coin's Opus fallback for a draw with no fresh builder host, the queue's 30-minute re-draw,
# dispatch's pre-flight fallback); absent, `none` or unreadable, every vendor draw waits for its builder host —
# bar a branch only a Claude run can move (waiting answers, ask-resume-road S7; a Redesign? question or a Cap park item
# on a coin draw: dispatch's run_vendor, the builder's pick per queue-no-eat S8 after the owner's "let's fix that" on
# a tripped breaker, 2026-12-13). One that none can wait for is no draw that stands either: a repo no builder host's
# row lets claim (`fresh`'s `stranded`: no checkout of it there, or its fence) falls back here, and the queue re-draws
# such an entry, whatever this says (vendor-draw-carry, 2026-12-05: nine entries of six repos no builder user had
# cloned waited 43 h for one). Nor does a coin's draw whose arm does not start stand for good (queue-root-cause S36; the
# owner's D3-B, 2026-12-16): the dispatch host's sweep draws it again by these odds among the arms with room, past
# wharf-runs/redraw-shut or wharf-runs/redraw-busy; never a forced word nor a typed pin.
# Principal workers retain their Opus xhigh fallback independently of this key (fallback_allowed).
OVERRIDE_KEY = "wharf-runs/draw-override"
STRANDED_WHY = "no builder host may claim this repo"   # that fallback's words in a draw's why; `draw` prints `stranded` by them
# Every arm 1 but Argon and Neon, one value on every host (the owner, 2026-11-14: "return claude arms back in builds. same odds for claude,
# codex, and agy - 2 models each"; 2026-11-20: "that build should fix all the limits to be the same"). Hosts with no
# live value drew 1:2:0:1:1:2 until then, never Argon, while one host's live line was already every arm 1.
# Neon and Hydrogen (google-models S3) were appended at 0; Hydrogen took Argon's weight by D1-B (the owner, 2026-11-22: "I want
# the new models used ASAP"), live first, the default since google-odds-default.
# The owner, 2026-11-23: Neon High 1 ("give worker brief and unsized neon-high at 1"), live first, the default since
# hydrogen-xhigh, which appended Hydrogen xhigh at 1: the owner named sr-worker only, and an unsized brief draws by these
# odds alone, so it draws Hydrogen xhigh too (a worker weighed it 0 then; the 2026-12-05 default below gives it 1).
# The owner, 2026-11-24: Opus xhigh for sr-worker briefs (below), appended here at 1 by opus-xhigh: an unsized brief draws
# by these odds alone, so it draws Opus xhigh too, which the owner's ask (sr-worker) did not name.
# Neon xhigh appended at 1 (2026-12-05): unsized briefs draw it too, although the owner named sr-worker.
ODDS_DEFAULT = (1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 1)   # ARMS order; existing base weights stay as written
ODDS_MAX = 1000                        # a weight past this is a typo, never odds
# The word's one grammar (S3 of the Argon doc): every copy is held to it, a case each (test_builder_coin.sh)
WORD_GRAMMAR = r"(%s):([0-9]|10):[0-9]{4}-[0-9]{2}-[0-9]{2}:[01]" % "|".join(x[0] for x in ARMS)
WORD_RE = re.compile(WORD_GRAMMAR)
ODDS_RE = re.compile(r"^\d+(?::\d+){2}(?::\d+:\d+(?::\d+){0,6})?$")   # 3 or 5 through 11 places
ODDS_NAMED_RE = re.compile(r"^([a-z0-9-]+)=(\d+)$")   # one arm's weight in the limit
ODDS_OLD_RE = re.compile(r"^(\d+)/(\d+)$")   # #459's row: n Sonnet draws in d, no Argon
ROTATION_LOG = "builder-rotation.jsonl"   # in LOGS, outside git; its fenced copy on the hosts ref (shippable)
ROTATION_RE = re.compile(r"^(?:until\s+)?(\d{4}-\d{2}-\d{2})$")
# The step's word beside the arm's (DISPATCH_ARM_STEP; the header's "One arm per step"): `kept:<session>` (the step's
# arm, first started in that session), `new` (a --next: a new step's own coin) or `redrawn:<why>` (the step's arm could
# not be kept: its weight 0 now, a confidential scope or a guarded repo that may not run its vendor). dispatch's and dispatch-queue's
# copies are held to it, a case each
STEP_WHY = ("odds0", "confidential")
STEP_GRAMMAR = r"kept:[A-Za-z0-9-]{1,64}|new|redrawn:(%s)" % "|".join(STEP_WHY)
STEP_RE = re.compile(STEP_GRAMMAR)


def rotation_window(today=None):
    """(end, why): the last day the rotation runs, or None and why it is off (autofinish-run's, its key)."""
    lines, bad = common.config_read(ROTATION_KEY)
    if bad:
        return None, "builder rotation off: %s unreadable (%s)" % (ROTATION_KEY, bad)
    if not lines:
        return None, "builder rotation off: no %s" % ROTATION_KEY
    # bootstrap.sh's config_values writes each word on its own line: joined, both forms read
    text = " ".join(l.strip() for l in lines if l.strip())
    m = ROTATION_RE.match(text)
    try:
        end = datetime.date.fromisoformat(m.group(1)) if m else None
    except ValueError:
        end = None
    if end is None:
        return None, "builder rotation off: %s says %r, not `until YYYY-MM-DD`" % (ROTATION_KEY, text[:60])
    if (today or datetime.date.today()) > end:
        return None, "builder rotation off: it ended %s" % end
    return end, "builder rotation on until %s" % end


ARM_DEAD = 3   # `arm --repo`: the word is dead by the owner's word read whole (dispatch's arm_redraw)
ARM_OWED = 4   # `arm --repo`: the owner's odds weigh the word's arm 0 now; the sweep re-draws it (dispatch's arm_redraw)
ARM_UNREAD = 5   # `arm --repo` on a builder row: its own key or registry copy does not read (dispatch's host road)
ARM_OFF = 6   # `arm`: the word's build shape is off in vendor.build (the owner's provider switch); every other verb's off
# answer stays ARM_OWED. Dispatch hands a Claude arm back owed only on this exit: a Claude weight of 0 keeps today's builder
# A builder row's verdicts that only its own copy can cause (a key that is there but does not read, a registry missing
# or torn, a core too old): the row's fault, its host breaker's (ARM_UNREAD). A value that reads but is malformed came
# from the owner unchanged (builder-host copies it), so every in-sync row says the same: ARM_OWED, judged on the
# owner's keys, never a strike on a healthy row (builder-config-strikes' landing review).
ROW_LOCAL_FENCES = ("the scope registry does not read", "no scope registry", "the core has no scope_rotates")


def builder_row():
    """True on a builder row (a `wharf-runs/only` or `wharf-runs/builder-source` file, or one that does not read: the
    narrowing claimable reads, and dispatch-rc's builder test), whose switch and odds may be copies made at make or
    live layers older than the owner's newest word: never judged there alone (dispatch's arm_redraw hands such a
    word to the owner's host, ARM_OWED)."""
    for key in ("wharf-runs/only", "wharf-runs/builder-source"):
        lines, bad = common.config_read(key)
        if bad or lines is not None:
            return True
    return False


# `_draw`'s why when every weighed arm's provider is off and Claude is on: firm, today's builder (draw_firm)
ROTATION_OFF_DISABLED = " every weighted build provider is disabled — today's builder"


def draw_firm(why, owner=False):
    """True when a draw that gave no word (`_draw`'s why) read the owner's word whole: the switch ended, a firm fence,
    the odds read and weighing nothing this brief may roll. An unreadable or malformed switch or odds key, a torn
    registry and the like say nothing of the owner's mind, nor does an absent switch on any host but the owner's (a yard
    node may lack the key): the sweep's re-draw then keeps the entry's word and its mark (dispatch-queue's
    owed_redraw_op). OWNER: this host is the dispatch host, where an absent switch is the owner's off, as `arm` reads it
    off a builder row."""
    why = str(why or "")
    if why.startswith("builder rotation off: it ended"):
        return True
    if owner and why == "builder rotation off: no %s" % ROTATION_KEY:
        return True
    if why.startswith("builder rotation fenced: "):
        return why.endswith((" does not rotate (rotation: false) — today's builder, no row",
                             " is in no scope — today's builder, no row"))
    if why.endswith(WALLED_ALL % GUARDED):   # the owner's guarded list and odds, both read
        return True
    return why.startswith("builder rotation off: ") and why.endswith(
        (" gives every arm 0", " weighs only arms with no road in dispatch yet", ROTATION_OFF_DISABLED)) or (
        why.startswith("builder rotation off: a ") and " brief draws 0 on every arm " in why
        and not why.endswith("SIZE_ODDS used)"))


def fence_verdict(primary):
    """(why, fields, firm): rotation_gate's verdict, FIRM True only for the two fences a registry that read and walked
    gives as the owner's word, a scope's `rotation: false` and a repo in no scope; a tear, an older core, a registry
    that does not walk, a `rotation` that is no bool and a missing registry say nothing of the owner's mind."""
    why, fields = rotation_gate(primary)
    firm = bool(why) and why.endswith((" does not rotate (rotation: false)", " is in no scope"))
    return why, fields, firm


def rotation_gate(primary):
    """(why, fields): why None when a build of this repo may rotate and be recorded, else why not; fields the
    row's `scope` and `confidential` (the core's scope_rotates, the one rule autofinish-run's fence asks too). It
    fails closed: a torn registry (asked first, AGENTS.md's fence trap), a scope it cannot walk, no scope, a scope
    whose `rotation` is false or not a bool, and a core older than scope_rotates."""
    reg, bad = common.read_registry()
    if bad:
        return "the scope registry does not read", {}
    rule = getattr(common, "scope_rotates", None)
    if rule is None:
        return "the core has no scope_rotates (older than scope-rotation)", {}
    ok, why, fields = rule(primary, reg)
    return (None, fields) if ok else (why, {})


GUARDED = "a guarded repo"
WALLED_ALL = " weighs only arms %s refuses — today's builder"   # `_draw`'s why, firm for GUARDED alone (draw_firm)


def vendor_wall(primary, confidential):
    """What keeps every vendor's builder off PRIMARY, or None: its confidential scope (CONFIDENTIAL, rotation_gate's
    field), or the guarded list (the core's `regatta/guarded` or the registry's `guarded`, by fenced_scopes, the vendor
    fence's own reading). berth offers a guarded repo to no builder row its own `hosts` does not name, and `fresh` calls
    it stranded only where some row was asked and refused, so a vendor arm drawn there stood with nobody to take it
    (327 h, measured 2026-12-19; guarded-draw).
    A list or registry that does not read walls too: Claude can always run the build, a wrong vendor draw waits."""
    if confidential:
        return "a confidential scope"
    unread = "a repo whose guarded list does not read"
    lines, why = common.config_read("regatta/guarded")
    if why or (lines is None and os.path.lexists(common.CONFIG / "regatta" / "guarded")):   # a dangling link reads as absent
        return unread
    reg, bad = common.read_registry()
    listed = (reg or {}).get("guarded")
    if bad or listed is not None and not (isinstance(listed, list) and all(isinstance(x, str) for x in listed)):
        return unread   # guarded_raw skips a value that is no list, so asked here
    try:
        return GUARDED if "guarded" in common.fenced_scopes(primary, reg or {}) else None
    except (AttributeError, TypeError, ValueError):   # a registry it cannot walk is never known open
        return unread


def rotation_fence(primary):
    """None when a build of this repo may rotate, else why not (rotation_gate's why)."""
    return rotation_gate(primary)[0]


def specced(text):
    """blueprintlib's brief_specced: the one reading dispatch's tier_run makes too (imported here alone: the
    draw, arm and row verbs dispatch runs never need it)."""
    import blueprintlib
    return blueprintlib.brief_specced(text)


def odds_of(text):
    """The weights per arm, in ARMS' order, of a row's `odds` in either form a row has held: `o:s:a` (since S3 of the
    Argon doc) or #459's `n/d` (n Sonnet draws in d, the rest Opus, no Argon); None for anything else. trim's reader (S6)."""
    t = "".join(str(text or "").split())
    m = ODDS_RE.match(t)
    if m:
        w = tuple(int(x) for x in t.split(":"))
        return w if all(x <= ODDS_MAX for x in w) else None
    m = ODDS_OLD_RE.match(t)
    if m:
        n, d = int(m.group(1)), int(m.group(2))
        return (d - n, n, 0) if 0 <= n <= d <= ODDS_MAX and d else None
    return None


def odds_text(w):
    return ":".join(str(x) for x in w)


def odds_named(text):
    """{arm: weight} of the limit's value, `opus-high=1,sonnet-high=2,argon-high=2` (spaces ignored, any order), or
    None: an arm ARMS lacks, one named twice, a weight that is no whole number up to ODDS_MAX."""
    out = {}
    names = [x[0] for x in ARMS]
    for part in "".join(str(text or "").split()).split(","):
        m = ODDS_NAMED_RE.match(part)
        if not m or m.group(1) not in names or m.group(1) in out or int(m.group(2)) > ODDS_MAX:
            return None
        out[m.group(1)] = int(m.group(2))
    return out


def named_text(named):
    """The limit's value as the draw reads it, in ARMS' order: the arms it names (an arm left out weighs 0)."""
    return ",".join("%s=%d" % (x[0], named[x[0]]) for x in ARMS if x[0] in named)




def claude_override():
    """True only when the owner's OVERRIDE_KEY says `claude`; absent, any other word or unreadable: the draw stands."""
    lines, bad = common.config_read(OVERRIDE_KEY)
    if bad or not lines:
        return False
    body = re.split(r"[#(]", " ".join(lines), maxsplit=1)[0].strip().lower()
    return body == "claude"


def read_odds():
    """(weights, why) from the fleet limit ODDS_KEY, in ARMS' order, or (None, why) when it does not read: absent, or
    written empty (`regatta limit get`'s reading of a plain key), is ODDS_DEFAULT; one word per line (bootstrap's
    config_values) reads as the line."""
    w, _, why = _read_odds()
    return w, why


def odds_unset() -> bool:
    """Whether builder-odds is absent or empty here, so its weights are the built-in default (the very tuple _read_odds
    hands back then), no word of the owner's."""
    return _read_odds()[0] is ODDS_DEFAULT


def _read_odds(key=ODDS_KEY, default=ODDS_DEFAULT):
    """(weights, text, why) of KEY, DEFAULT where it is absent or empty; (None, None, why) where it does not read. One
    reader for builder-odds and the size keys (SIZE_KEYS), so `regatta limit` takes the same values for each."""
    dtext = named_text({x[0]: w for x, w in zip(ARMS, default)})
    lines, bad = common.config_read(key)
    if bad:
        return None, None, "%s unreadable (%s)" % (key, bad)
    if not lines:
        return default, dtext, "%s's default %s" % (key, dtext)
    # a note after `#` or `(` is no text, as in kicklib's readers, and it may span lines (one word per line); an arm per
    # word, split by commas, spaces or lines, reads as one value (the S3 landing review, 2026-11-04)
    body = re.split(r"[#(]", " ".join(lines), maxsplit=1)[0]
    text = ",".join(t for t in re.split(r"[\s,]+", body) if t)
    if not text:
        return default, dtext, "%s's default %s" % (key, dtext)
    # a positional live value (`0:0:0:1:1`, S8) can stand ahead of a named base line, as live_merge leaves it: the first
    # value wins when it reads as positional, an arm it omits weighing 0
    first = text.split(",", 1)[0]
    positional = odds_of(first) if ":" in first else None
    if positional is not None:
        w = tuple(positional) + (0,) * (len(ARMS) - len(positional))
        return w, first, "%s %s" % (key, first)
    named = odds_named(text)
    if named is None:
        return None, None, "%s says %r, not `opus-high=W,sonnet-high=W,argon-high=W` (whole weights)" % (key, text[:60])
    return tuple(named.get(x[0], 0) for x in ARMS), named_text(named), "%s %s" % (key, named_text(named))


# ---- a bug fix's own odds (fix-odds S1; the owner, 2026-12-22: "you can start drawing which model to send fixes to") --
# FIX_KEY, in builder-odds' forms, is a bug fix's weights alone, in place of builder-odds and of its size key (neither
# multiplied in: a 0 there stays no 0 here). Unset (absent, empty or `none`, the limits file's default) or unread, a fix
# draws as every build does. A bug fix is told by autofinish's fix_branch, the one rule its size cap holds a fix by,
# loaded from beside this file only where the key is set (fix_weights) or a row is written (write_row's `fix`).
FIX_KEY = "wharf-runs/builder-odds-fix"
FIX_UNSET = "none"
FIX_UNTOLD = "%s: whether this is a bug fix could not be told, autofinish's rule does not load" % FIX_KEY
FIX_MARK = "-bl-bug-"   # in every fix branch's name (a case holds it to autofinish's FIX_TOPIC): without it, no fix
_FIX_RULE = []
_FIX_LOCK = threading.Lock()   # common.load_source-style loads take no import lock (traps-portable): one load


def fix_odds() -> tuple:
    """(weights, text, why, unread) of FIX_KEY: its weights where it is set and reads; (None, None, why, False) where
    it is unset (absent, empty after its notes, or `none`); (None, None, why, True) where it does not read."""
    lines, bad = common.config_read(FIX_KEY)
    if bad:
        return None, None, "%s unreadable (%s)" % (FIX_KEY, bad), True
    words = [t for t in re.split(r"[\s,]+", re.split(r"[#(]", " ".join(lines or ()), maxsplit=1)[0]) if t]
    if not words or [t.lower() for t in words] == [FIX_UNSET]:
        return None, None, "%s unset: a fix draws as a build does" % FIX_KEY, False
    w, text, why = _read_odds(FIX_KEY, ODDS_DEFAULT)
    if w is None:
        return None, None, why, True
    return w, text, why, False


FIX_MODULE = "buildercoin_autofinish"   # the loaded rule's sys.modules key: a fresh buildercoin load (helm's load_peer) reuses it


def _fix_rule() -> "object | None":
    """autofinish's module (its fix_branch, BRANCH_RE and FIX_TOPIC), or None where it does not load. Loaded once a
    process, the caller's sys.path put back after (autofinish's top level inserts its own folders)."""
    with _FIX_LOCK:
        if not _FIX_RULE:
            mod = sys.modules.get(FIX_MODULE)
            if mod is None:
                before = sys.path[:]
                try:
                    import importlib.machinery
                    import importlib.util
                    ld = importlib.machinery.SourceFileLoader(FIX_MODULE, os.path.join(HERE, "autofinish"))
                    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
                    ld.exec_module(mod)  # cq: path-load autofinish has no .py: its fix_branch is the one fix rule (fix-odds S1)
                    if not callable(getattr(mod, "fix_branch", None)) or not all(hasattr(mod, n) for n in ("BRANCH_RE", "FIX_TOPIC")):
                        mod = None
                except (Exception, SystemExit):   # cq: broad-except a rule that will not load tells no fix: a build's road
                    mod = None
                finally:
                    sys.path[:] = before
                if mod is not None:
                    sys.modules[FIX_MODULE] = mod
            _FIX_RULE.append(mod)
        return _FIX_RULE[0]


def fix_of(branch: str) -> tuple:
    """(fix, issue) for a run of BRANCH: whether it is a bug fix by autofinish's fix_branch, and its issue number (the
    topic's `bl-bug-<n>-`); (None, None) where that rule does not load, (False, None) for every other branch."""
    if not branch:
        return False, None
    af = _fix_rule()
    if af is None:
        return None, None
    if not af.fix_branch(branch):
        return False, None
    m = af.BRANCH_RE.match(branch)
    n = re.match(r"(\d+)(?:-|$)", m.group("topic")[len(af.FIX_TOPIC):]) if m else None   # fix_riders' `bl-bug-(\d+)`
    return True, (int(n.group(1)) or None) if n else None


def fix_weights(branch: str) -> "tuple | None":
    """(weights, text, why) a run of BRANCH draws by, and every reader judges its word by, where it is a bug fix and
    FIX_KEY is set: that key's weights alone. (None, None, why) for a fix whose key does not read, and, while the key is
    set but the fix rule does not load, for a branch that may be one (FIX_MARK in its name); both draw as a build, said.
    None for any other run, or an unset key, which never loads the rule."""
    if not branch:
        return None
    w, text, why, unread = fix_odds()
    if w is None and not unread:
        return None
    fix = fix_of(branch)[0]
    if fix is None:
        return (None, None, FIX_UNTOLD) if FIX_MARK in branch else None
    if not fix:
        return None
    return (w, text, why) if w is not None else (None, None, why)


def class_fix(branch: str, brief_class: str = "") -> "tuple | None":
    """fix_weights of BRANCH for a run whose brief is of BRIEF_CLASS: None for principal-worker, whose own key stands
    alone on a bug fix's branch too, since FIX_KEY may weigh arms no principal tier runs (Codex's, any below xhigh)."""
    return None if brief_class == PRINCIPAL_CLASS else fix_weights(branch)


def fix_unread(branch: str, brief_class: str = "") -> "str | None":
    """Why BRANCH's fix weights could not be told, else None: FIX_KEY unreadable for a bug fix (an I/O failure, never a
    malformed value or bytes that do not decode, the owner's own and builder-odds' to judge), or the key set while the fix rule does not load. No word of the
    owner's, so a judge that would settle the word for good waits: the sweep's owed re-draw whatever builder-odds weigh
    its arm, `arm --repo` on a builder row where they weigh it 0."""
    fw = class_fix(branch, brief_class)
    if not fw or fw[0] is not None or fw[2].endswith("(not UTF-8)"):
        return None
    return fw[2] if fw[2].startswith(("%s unreadable" % FIX_KEY, FIX_UNTOLD)) else None


def judged_odds(branch: str = "", brief_class: str = "") -> tuple:
    """(weights, why) a drawn word of a run of BRANCH is judged by, unsized as `arm --repo` judges it at fire: a fix's
    own odds (fix_weights) where they are in force, else builder-odds (read_odds); (None, why) where those do not read.
    A principal-worker brief's is its own key alone (size_odds), so base or fix odds weighing a word that key weighs 0
    never put it back owed for ever. The queue's redraw and its sweep ask this, so they weigh a word as the draw rolled it."""
    if brief_class == PRINCIPAL_CLASS:
        return size_odds(PRINCIPAL_CLASS)
    w, why = read_odds()
    if w is None:   # the coin is off for every run then, a fix's included (_draw)
        return w, why
    fw = fix_weights(branch)
    if fw and fw[0] is not None:
        return fw[0], fw[2]
    return w, "%s; %s" % (why, fw[2]) if fw else why   # a fix key set but not in force is named too


# ---- the steer (account-drain S5, docs/account-drain-2026-11-25.md: "The walk, the steer and the backlog seam") ----
# The desk's plan carries a weight per vendor (lighthouse's drain plan: needed ÷ achieved over its draining logins, within
# ¼ to 4, expiring at that vendor's reset); every host's sweep copies it into the log dir (dispatch-queue's drain copy).
# Since work-sizing S4 (R6) no draw applies or logs them, whatever lighthouse/drain's mode says: steer_weights reads
# `off`, and the owner's odds roll. steer_weights, steered and road_weights stay for helm's backlog slack; drain_mode,
# steer_moves, steer_note and steer_log have no caller left.
STEER_COPY = "drain-copy.json"
STEER_MAX_AGE = 2 * 3600     # s: a plan published longer ago steers nothing (account's DRAIN_PLAN_MAX_AGE)
STEER_SKEW = 600             # s: a plan stamped this far ahead of this host's clock still reads
STEER_BOUNDS = (0.25, 4.0)
STEER_LOG_GAP = 15 * 60      # s: one `steer` row in drain.jsonl per mode and weights in this long
STEER_LOG_TAIL = 262144
STEER_TIMEOUT = 20           # s for account's drain-mode
_STEER = []


def drain_mode():
    """(mode, why) of this host's lighthouse/drain line, as account's `drain-mode` reads it (one reader, the trial
    `regatta limit` runs); a line, a tool or a call that does not answer is `off` (R6: it only widens)."""
    tool = os.environ.get("BUILDERCOIN_ACCOUNT") or os.path.join(os.path.dirname(os.path.dirname(HERE)), "lighthouse", "bin", "account")
    if not os.path.isfile(tool):
        tool = str(common.tool("account") or "")
    if not tool:
        return "off", "no account tool here"
    try:
        r = subprocess.run([sys.executable, tool, "drain-mode"], capture_output=True, text=True, timeout=STEER_TIMEOUT,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        return "off", "account drain-mode did not answer (%s)" % type(e).__name__
    m = re.fullmatch(r"mode=(on|advise|off)", (r.stdout or "").strip())
    if r.returncode or not m:
        return "off", "lighthouse/drain does not read (%s)" % ((r.stderr or "").strip().splitlines() or ["exit %d" % r.returncode])[-1][:120]
    return m.group(1), "lighthouse/drain mode=%s" % m.group(1)


def steer_copy(now=None):
    """({agent: weight}, why) of the desk's plan as this host's sweep copied it: {} with why for none, a torn or stale
    copy, or one stamped ahead; an entry past its reset or whose weight is outside STEER_BOUNDS is left out (1)."""
    now = time.time() if now is None else now
    try:
        d = json.loads((Path(common.LOG_DIR) / STEER_COPY).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}, "no copy of the desk's plan here"
    except Exception as e:   # noqa: BLE001  # cq: broad-except a copy that does not read steers nothing
        return {}, "the plan's copy does not read (%s)" % type(e).__name__
    plan = d.get("drain") if isinstance(d, dict) else None
    if not isinstance(d, dict) or d.get("torn"):
        return {}, "the plan's copy is torn"
    if not isinstance(plan, dict) or plan.get("v") != 1 or isinstance(plan.get("at"), bool) \
            or not isinstance(plan.get("at"), (int, float)):
        return {}, "no plan in the copy" if plan is None else "the plan does not read"
    if now - plan["at"] < -STEER_SKEW:
        return {}, "the plan is stamped ahead of this host's clock"
    if now - plan["at"] > STEER_MAX_AGE:
        return {}, "the plan is %d min old" % ((now - plan["at"]) // 60)
    vens = plan.get("vendors")
    if not isinstance(vens, dict):
        return {}, "the plan carries no vendor weights" if vens is None else "the plan's vendors do not read"
    out = {}
    for k, e in vens.items():
        w, end = (e or {}).get("weight") if isinstance(e, dict) else None, (e or {}).get("resets") if isinstance(e, dict) else None
        if (k in AGENT_NEED or k == "claude") and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (w, end)) \
                and STEER_BOUNDS[0] <= w <= STEER_BOUNDS[1] and end > now:
            out[k] = float(w)
    return out, "the desk's plan of %s" % time.strftime("%H:%M", time.localtime(plan["at"]))


def steer_weights():
    """(weights {agent: w}, mode, why): disabled by work-sizing S4 (R6) — the week's budget never changes builder
    weights, so the draw rolls the owner's odds and tier-word weights alone regardless of any draining plan."""
    if not _STEER:
        _STEER.append(({}, "off", "disabled by work-sizing R6: the week's budget does not change builder weights"))
    return _STEER[0]


def steered(weights, steer):
    """WEIGHTS (whole numbers) with each arm's times its agent's steer weight, every arm scaled by 100 so the roll stays
    whole: an owner's 0 stays 0, and an arm whose agent has no weight keeps its share (×1)."""
    return tuple(w * int(round(100 * steer.get(ARMS[i][3], 1.0))) for i, w in enumerate(weights))


def steer_moves(weights, steer):
    """Whether STEER changes the roll of WEIGHTS: two arms the roll weighs carry different multipliers (a uniform one,
    a confidential draw's Claude arms alone, changes no arm's odds)."""
    return len({int(round(100 * steer.get(ARMS[i][3], 1.0))) for i, w in enumerate(weights) if w}) > 1


def steer_note(steer, mode):
    """The draw line's word for the steer: what it applied (`on`) or would apply (`advise`)."""
    if mode == "off" or not steer:
        return ""
    ws = " ".join("%s×%s" % (k, ("%g" % v)) for k, v in sorted(steer.items()))
    return "; steer %s: %s" % ("applied" if mode == "on" else "advise, not applied", ws)


def steer_log(steer, mode):
    """A `steer` row in the log dir's drain.jsonl (account's log_once shape: one lock over the tail read and the append),
    unless one with the same mode and weights stands within STEER_LOG_GAP; nothing in `off` or with no weight. Names no
    repo. Never raises: the draw has decided."""
    if mode == "off" or not steer:
        return
    try:
        p = Path(common.LOG_DIR) / "drain.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        weights = {k: steer[k] for k in sorted(steer)}
        with open(p, "a+b") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            at = int(time.time())
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - STEER_LOG_TAIL))
            for line in reversed(f.read().decode("utf-8", "replace").splitlines()):
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if (isinstance(r, dict) and r.get("kind") == "steer" and r.get("mode") == mode and r.get("weights") == weights
                        and isinstance(r.get("at"), (int, float)) and abs(at - r["at"]) < STEER_LOG_GAP):
                    return
            f.seek(0, os.SEEK_END)
            f.write((json.dumps({"kind": "steer", "at": at, "host": common.host_name(), "mode": mode,
                                 "applied": mode == "on", "weights": weights}) + "\n").encode("utf-8"))
    except Exception:   # noqa: BLE001  # cq: broad-except the row is a log; the draw has decided
        pass


def road_weights(weights, at_draw=False):
    """WEIGHTS with every arm whose agent has no road here weighing 0: an arm dispatch cannot run is never rolled, so
    until its road lands (S4 of docs/argon-builder-arm-2026-11-03.md) the odds are the other arms' (1:2:2 draws as 1:2),
    never Opus in its place: a road-less fallback would move the owner's Sonnet share to Opus and yield no vendor row
    (the S3 landing review, 2026-11-04). The fallback stays for a draw whose builder host is not fresh."""
    return tuple(w if has_road(ARMS[i][3], at_draw) else 0 for i, w in enumerate(weights))


def coin_of(r, weights=ODDS_DEFAULT):
    """The coin for a roll r in range(sum(weights)): the arms take the rolls in ARMS' order, each its weight's share."""
    for coin, w in enumerate(weights):
        if r < w:
            return coin
        r -= w
    raise ValueError("roll past the weights")


def rotates(text):
    """blueprintlib's brief_rotates: "specced", "plain", or None."""
    import blueprintlib
    old = blueprintlib.brief_rotates(text)
    return gpt_class(text) or old


PRINCIPAL_CLASS = "principal-worker"
PRINCIPAL_ARMS = ("opus-xhigh", "neon-xhigh")   # the only arms the principal class key may weigh (size_odds)


def gpt_class(text):
    """The size class of a worker/Sonnet (gpt-mid), sr-worker/Opus (gpt-big) or principal-worker brief, which the draw
    weighs by its size's weights (sized_weights); principal-architect and every other class stay on blueprintlib's rule.
    principal-worker reads its own key alone; gpt-big and gpt-mid return None while builder-odds does not read, so such a
    brief keeps today's builder as the draw would. Worker and sr-worker keep their GPT arm's name, as rows written since
    S8 carry it (trim's `brief_class`).
    """
    size = gpt_size(text)
    if size == PRINCIPAL_CLASS:
        return size
    w, _ = read_odds()
    if w is None:
        return None
    return size


def redraw_class(text: str, own: object = None) -> "str | None":
    """The class a queued build is drawn again by: its brief TEXT's (rotates), or OWN, the one its entry carries, where the
    brief has no Tier: line (a fix round's, whose fire keeps the arm carried to it). None: the coin draws nothing for it."""
    import blueprintlib
    if blueprintlib.TIER_LINE_RE.search(text or ""):
        return rotates(text)
    return own if isinstance(own, str) and own in (*SIZE_ODDS, "specced", "plain") else None


# each arm's weight for a brief of each size, multiplied into wharf-runs/builder-odds by sized_weights (except
# principal-worker, which reads its own weights alone so Claude-off base odds keep its 1:1); 0 is never drawn
# for the size (sized_keeps; at fire only a Claude word is dropped for it). Coin order opus, sonnet, argon, gpt-big,
# gpt-mid, carbon, neon, hydrogen, hydrogen-xhigh, opus-xhigh, neon-xhigh (both Neons for sr-worker;
# Hydrogen at both levels and Neon High for worker, the owner's 2026-12-05 odds). These are the defaults: the fleet
# limits SIZE_KEYS replace them live (`regatta limit set builder-odds-worker …`), read as builder-odds is, at the draw
# and again at fire (the owner, 2026-11-16: "we can't build this every time"). The owner, 2026-11-16: a worker
# brief draws 1:2:2:1:2:1 "to see if the smaller builds benefit from larger models"; an sr-worker brief 4:0:1:2:0:2 —
# "1 argon for 2 carbons", and GPT "2 draws instead of 4 ... as we're spending a bit more than we can". Before, each
# vendor kept its whole share over the arms of its size (4:0:2:4:0:2 and 0:4:2:0:4:2 at equal odds, 2026-11-14).
# The owner, 2026-11-17: "save Gemini tokens" — worker Argon 2→1, Carbon →0; sr-worker Carbon 2→1, Argon 1→0 (written
# live then); 2026-11-20: "fix all the limits to be the same": those values are the default since vendor-foreground's
# fix round (the skipper's pick, 2026-11-21), so a host with no live value draws what the others do.
# The owner, 2026-11-23: a worker brief Neon High 1 beside Hydrogen High; an sr-worker brief Hydrogen High and Hydrogen
# xhigh 1 each ("sr worker should get hydrogen-high and hydrogen-xhigh arms", "each at weight 1"), live first (Hydrogen
# xhigh could not be: a live value naming an arm buildercoin lacks turns the coin off), the default since hydrogen-xhigh.
# The owner, 2026-11-24, for an sr-worker brief: "Opus xhigh 1, opus high 3, sol-xhigh 1, sol-high 1, hydrogen-high 2,
# hydrogen-xhigh 1, carbon 1", live first but Opus xhigh (the same reason), the default since opus-xhigh; a worker brief
# never draws Opus xhigh.
# The owner, 2026-12-05: "sr worker should be neon high / neon xhigh, and worker brief should be hydrogen high /
# hydrogen xhigh / neon high". Neon takes the sr-worker Hydrogen weights (2, 1); workers gain Hydrogen xhigh 1.
# The owner, 2026-12-05, for principal-worker: "let's add neon xhigh as an alternative for this draw. 1:1 probability".
SIZE_ODDS = {
    "gpt-big": {"opus-high": 3, "sonnet-high": 0, "argon-high": 0, "gpt-big": 1, "gpt-mid": 1, "carbon-high": 1,
                "neon-high": 2, "hydrogen-high": 0, "hydrogen-xhigh": 0, "opus-xhigh": 1, "neon-xhigh": 1},
    "gpt-mid": {"opus-high": 1, "sonnet-high": 2, "argon-high": 0, "gpt-big": 1, "gpt-mid": 2, "carbon-high": 0,
                "neon-high": 1, "hydrogen-high": 1, "hydrogen-xhigh": 1, "opus-xhigh": 0, "neon-xhigh": 0},
    "principal-worker": {"opus-high": 0, "sonnet-high": 0, "argon-high": 0, "gpt-big": 0, "gpt-mid": 0,
                         "carbon-high": 0, "neon-high": 0, "hydrogen-high": 0, "hydrogen-xhigh": 0,
                         "opus-xhigh": 1, "neon-xhigh": 1},
}


SIZE_KEYS = {"gpt-big": "wharf-runs/builder-odds-sr-worker", "gpt-mid": "wharf-runs/builder-odds-worker",
             "principal-worker": "wharf-runs/builder-odds-principal-worker"}


def size_default(size):
    """SIZE_ODDS[SIZE] in ARMS' order: the size key's default (limit.sh holds the limits file's column to it)."""
    return tuple(SIZE_ODDS[size].get(x[0], 0) for x in ARMS)


def size_odds(size):
    """(weights, why) of SIZE in ARMS' order: its live key (SIZE_KEYS) where set, else SIZE_ODDS. A value that does not
    read (`regatta limit` refuses one, so only a hand edit) falls back to SIZE_ODDS and says so (the draw's line
    carries the why): the rotation stays on. A size SIZE_ODDS lacks weighs every arm 0."""
    if size not in SIZE_ODDS:
        return (0,) * len(ARMS), "no size %r" % size
    default = size_default(size)
    w, _, why = _read_odds(SIZE_KEYS[size], default)
    if w is None:
        return default, "%s; SIZE_ODDS used" % why
    if size == PRINCIPAL_CLASS:
        # a principal-worker runs at xhigh only, never a Codex arm (the landing review): the class key may weigh only
        # PRINCIPAL_ARMS, every other arm read as 0 here, so the draw, `keeps`, `_arm_odds` and the sweep's re-draws
        # never roll an arm the fire would refuse for good or run below xhigh, a hand edit of the key included
        w = tuple(x if ARMS[i][0] in PRINCIPAL_ARMS else 0 for i, x in enumerate(w))
    return w, why


def sized_keeps(coin, size):
    """Whether arm COIN may take a brief of SIZE (gpt-big, gpt-mid): its size weight (size_odds) is above 0. One rule
    for the draw and for dispatch's arm_keep_gpt at fire (`keeps`), so a word drawn here is never dropped there for its
    arm, while both read the same value."""
    return size_odds(size)[0][coin] > 0


def sized_weights(weights, size):
    """WEIGHTS for a brief of SIZE: for principal-worker, its own weights alone (outside builder-odds's Claude-off 0);
    for worker and sr-worker, each arm's builder-odds weight times its size weight (size_odds), so an arm the odds turn
    off (0) stays off for both sizes, and 1:1:1:1:1:1 draws the size's weights as written."""
    sw = size_odds(size)[0]
    if size == PRINCIPAL_CLASS:
        return sw
    return tuple(w * sw[i] for i, w in enumerate(weights))


def gpt_size(text):
    """The GPT arm of this brief's size, whatever the odds read: gpt_class's rule, and at fire the test of a drawn word.
    blueprintlib's brief_size holds the rule, so wharf check judges a step by the size dispatch draws by."""
    import blueprintlib
    return blueprintlib.brief_size(text)


def has_road(agent, at_draw=False):
    """Whether dispatch runs AGENT's arm here: ROADS; at the draw also DISPATCH_COIN_ROADS (the tests', never the fire's)."""
    extra = os.environ.get("DISPATCH_COIN_ROADS", "").split(",") if at_draw else []
    return agent in ROADS or agent in extra


# s: `fresh` may wait 45 s for the hosts clone's lock and 30 s for its fetch, then answers from its cached copy; a
# shorter bound killed a draw a busy queue only delayed and fell it to Opus (the landing review, 2026-11-06)
FRESH_TIMEOUT = 90


def builder_host(primary, need, needs=(), pin="", other_than="", peers=False):
    """(host, None, False) for a builder host the hosts ref shows fresh, whose features line names NEED and the run's own
    NEEDS, which may take PRIMARY and is the run's PIN when it has one — a host that may claim the whole run — or (None,
    why not, stranded): dispatch-queue's `fresh` decides; any answer but its 0 is none (fail to Opus). STRANDED: `fresh`
    said no builder host's row lets it claim PRIMARY (no checkout there, or its fence), so no wait brings one
    (vendor-draw-carry): the draw falls back whatever the draw-override says. OTHER_THAN: a host left out. PEERS: hosts'
    features from their rows too, for a builder row, whose features file names itself alone."""
    q = os.path.join(HERE, "dispatch-queue")
    want = ",".join(sorted({need} | {n for n in needs if n}))
    try:
        with subprocess.Popen([sys.executable, q, "fresh", "--repo", primary, "--needs", want] +
                              (["--pin", pin] if pin else []) + (["--other-than", other_than] if other_than else []) +
                              (["--peer-rows"] if peers else []), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, stdin=subprocess.DEVNULL, start_new_session=True) as child:
            try:
                stdout, stderr = child.communicate(timeout=FRESH_TIMEOUT)
            except BaseException:
                # git's fetch inherits these pipes. Killing the queue process
                # alone leaves communicate waiting for its network child.
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
                child.communicate()
                raise
            r = subprocess.CompletedProcess(child.args, child.returncode, stdout, stderr)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "the hosts ref did not answer (%s)" % type(e).__name__, False
    try:
        out = json.loads((r.stdout.strip().splitlines() or ["{}"])[-1])
    except ValueError:
        out = {}
    hosts = out.get("hosts") if isinstance(out, dict) else None
    if r.returncode == 0 and isinstance(hosts, list) and hosts:
        return str(hosts[0]), None, False
    why = (out.get("why") if isinstance(out, dict) else None) or (r.stderr.strip().splitlines() or [""])[-1][:160]
    stranded = r.returncode == 3 and isinstance(out, dict) and out.get("stranded") is True
    return None, why or "dispatch-queue fresh exit %d" % r.returncode, stranded


def read_jsonl(path):
    """The rows of a JSONL file, each an object; a line that does not parse is skipped; none for no file."""
    out = []
    try:
        with open(path, errors="replace") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if isinstance(d, dict):
                    out.append(d)
    except OSError:
        pass
    return out


def row_word(r):
    """The step's word in a row: the arm the coin drew — a fallback's vendor arm, never the Opus that stood in for it, so a
    step whose one run fell back keeps its vendor arm and asks for a builder host again — or None for a row that does not
    read."""
    try:
        coin = int(r["coin"])
        if isinstance(r["coin"], bool) or not 0 <= coin < len(ARMS):
            return None
        w = "%s:%d:%s:%d" % (ARMS[coin][0] if r.get("fallback") is True else r["arm"], coin, r["until"], bool(r.get("forced")))
    except (KeyError, TypeError, ValueError):
        return None
    return w if arm_of(w, shape=False) else None


def same_repo(r, primary):
    """Whether row R is of PRIMARY (a real path here): this host's row by its own real path, a row from the hosts ref by
    the registry key it carries in its place (shippable), or by its name where it went with none."""
    p = r.get("primary")
    if isinstance(p, str) and p.startswith("/"):
        return os.path.realpath(p) == primary
    if isinstance(p, str) and p:
        return common.repo_key(primary) == p
    return not p and bool(r.get("repo")) and r.get("repo") == os.path.basename(primary)


def local_rows():
    """This host's builder rows."""
    return read_jsonl(os.path.join(LOGS, ROTATION_LOG))


# s: the hosts ref's read at the draw (a fetch of 30 s at most, then its cached copy); past it the last fetch, then this
# host's own rows alone, decide. Shorter than `fresh`'s FRESH_TIMEOUT; the two together can pass the 100 s the ask's resume
# gives a dispatch (a vendor arm's builder_host read after this one): only when the clone's lock or a fetch stalls, and
# a resume past its cap stays in the outbox and is retried
FLEET_TIMEOUT = 60
CACHED_TIMEOUT = 15


def _queue(args, timeout):
    """`dispatch-queue ARGS` as a CompletedProcess, its whole group killed past TIMEOUT (git's fetch inherits the pipes,
    as builder_host's), or the exception's name as a string."""
    q = os.path.join(HERE, "dispatch-queue")
    try:
        with subprocess.Popen([sys.executable, q] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                              stdin=subprocess.DEVNULL, start_new_session=True) as child:
            try:
                stdout, stderr = child.communicate(timeout=timeout)
            except BaseException:  # cq: broad-except re-raised after the group kill
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
                child.communicate()
                raise
            return subprocess.CompletedProcess(child.args, child.returncode, stdout, stderr)
    except (OSError, subprocess.TimeoutExpired) as e:
        return type(e).__name__


def fleet_rows(branch, cached=False, copies=None):
    """(rows, why): every other host's builder rows of BRANCH on the hosts ref (`dispatch-queue rotation get`), this
    host's own left to its file here; ([], why) when the ref did not answer. CACHED reads the last fetch, no network.
    COPIES, a dict, takes {host: when its copy was put}: what a host did after that, its rows cannot say."""
    out, why = None, None
    # the fetch first, then the last fetch: a clone lock held past FLEET_TIMEOUT (a gc) would otherwise leave this host's
    # rows alone to decide, and a step another host started would draw a fresh coin
    for c in ([True] if cached else [False, True]):
        r = _queue(["rotation", "get", "--branch", branch] + (["--cached"] if c else []),
                   CACHED_TIMEOUT if c else FLEET_TIMEOUT)
        if isinstance(r, str):
            why = "the hosts ref did not answer (%s)" % r
            continue
        try:
            got = json.loads((r.stdout.strip().splitlines() or ["{}"])[-1])
        except ValueError:
            got = None
        if r.returncode == 0 and isinstance(got, dict):
            out = got
            break
        why = (r.stderr.strip().splitlines() or ["dispatch-queue rotation get exit %d" % r.returncode])[-1][:160]
    if out is None:
        return [], why
    said = why and "%s; the last fetch decided" % why
    me = re.sub(r"[^a-z0-9._-]", "_", (os.environ.get("DISPATCH_HOST") or common.host_name() or "").lower())
    rows, torn = [], []
    hosts = out.get("hosts") if isinstance(out.get("hosts"), dict) else {}
    if cached and not hosts and not said and not out.get("unreadable"):
        said = "no copy of the hosts ref fetched here yet"   # an empty last fetch is no answer about any host
    for h, p in sorted(hosts.items()):
        if h == me:
            continue
        rs = p.get("rows") if isinstance(p, dict) else None
        if not isinstance(rs, list):
            torn.append(str(h))
            continue
        rows += [x for x in rs if isinstance(x, dict)]
        if copies is not None:
            copies[h] = p.get("at")
        kept = p.get("kept_turns")
        if not branch and isinstance(kept, dict):   # the turns that host's kept rows had, for helm's card: no branch, no repo
            rows += [{"host": h, "arm": a, "turn_started_at": at} for a, at in kept.items()]
    why = "; ".join(str(x) for x in (out.get("offline") or out.get("unreadable") or said,
                                     ("the copy of %s does not read" % ", ".join(torn)) if torn else None) if x)
    return rows, why or None


def step_of(rows, primary, branch, unknown=None):
    """The step's arm in ROWS (any host's), or None: walking PRIMARY's BRANCH newest first, the first row whose run
    started gives it — {word, session: the step's first started session, host, ts, fallback: that run was Opus's}; a never-started row is passed
    over (a draw that never started does not stick), bar one that opened a step (a --next's, `step: new`), which ends
    the walk: that step has no started draw yet; so does a started row whose word does not read here (an arm a newer
    host has: its step is unknown, never the step before's). UNKNOWN, a list, takes that row: None alone does not tell it
    from a step with no started draw."""
    mine = sorted((r for r in rows if r.get("branch") == branch and same_repo(r, primary)),
                  key=lambda r: str(r.get("ts") or ""))
    for r in reversed(mine):   # reversed(sorted()): of a tie in whole seconds the row written last comes first
        if r.get("never_started") is True:
            if r.get("step") == "new":
                return None
            continue
        w = row_word(r)
        if not w:
            if unknown is not None:
                unknown.append(r)
            return None
        first = r.get("kept_from") if isinstance(r.get("kept_from"), str) and r.get("kept_from") else r.get("session")
        first = str(first or "")
        if not STEP_RE.fullmatch("kept:" + first):
            if unknown is not None:
                unknown.append(r)
            return None
        return {"word": w, "session": first, "host": r.get("host"), "ts": r.get("ts"),
                "fallback": r.get("fallback") is True}
    return None


def step_arm(primary, branch, fleet=True, cached=False, unknown=None):
    """(found, why): the step's arm for a run of PRIMARY's BRANCH (step_of) over this host's rows and, with FLEET, every
    other host's on the hosts ref; WHY says a fleet that did not answer (then this host's rows alone decided).
    UNKNOWN as step_of takes it."""
    rows, why = local_rows(), None
    if fleet:
        more, why = fleet_rows(branch, cached)
        rows = rows + more
    return step_of(rows, primary, branch, unknown), why


def _fallback_name(coin: int, brief_class: str = "") -> str:
    """The Opus arm name in place of a vendor COIN: opus-xhigh for principal-worker's Neon xhigh, else opus-high."""
    return ARMS[9][0] if brief_class == PRINCIPAL_CLASS and coin == 10 else ARMS[0][0]


PREFLIGHT_LIMIT_WORDS = "agy pre-flight: usage limit: "   # dispatch's pre-flight verdict for a login past its limits


def _principal_fallback_on():
    """Whether principal-worker's fallback arm (opus-xhigh) has a build shape in the role table: with Claude's switched
    off, the arm missing or the table unread, its word could not fire, so the draw stands and waits for its Antigravity
    host as every draw does. It never raises: the sweep asks outside any try."""
    try:
        return arm_of("%s:10:2099-01-01:0" % ARMS[9][0]) is not None
    except Exception:  # cq: broad-except no readable shape is no fallback; the owner's draw-override is still read
        return False


def _principal_peers(brief_class: str) -> dict:
    """builder_host's keywords for a principal draw on a builder row: the other hosts by their rows, since its fallback
    needs no override and its features file names itself alone. Every other draw reads as it did, and stands."""
    return {"peers": True} if brief_class == PRINCIPAL_CLASS and builder_row() else {}


# run-vendor's pre-flight words for a fault of the host it ran on (its user, wall, CLI, feature, sign-in, login or
# catalog: vendorlib's _preflight, agybuild's preflight, the agy adapter), never one the branch or the repo carries to
# every host (the fence, the principal gate). test_vendor.py takes the words from those functions
HOST_FAULT_RE = re.compile(r"(?:vendor pre-flight fallback: )?(?:agy |no agy |no antigravity |.*\bagy --help )")


def peer_builder(brief_class: str, why: str, repo: str, needs: str, here: str) -> "str | None":
    """Another fresh Antigravity host that may take a principal-worker build whose pre-flight failed on HERE by that
    host's own fault, or None. The Opus xhigh fallback is for no fresh builder host: one broken row among healthy ones
    keeps the draw, its arm class and its breaker, or every Neon draw it claimed would turn to Opus unseen."""
    if brief_class != PRINCIPAL_CLASS or not here or not HOST_FAULT_RE.match(why or ""):
        return None
    need = AGENT_NEED["antigravity"]
    return builder_host(repo, need, [n for n in re.split(r"[,\s]+", needs) if n and n != need], other_than=here)[0]


def fallback_allowed(brief_class="", why=""):
    """Principal workers retain their Opus fallback; other draws need the owner's override. A pre-flight WHY saying the
    builder's login is past its limits is no busy or dead builder: a principal draw waits for it (dispatch's
    vendor-limit road, this host skipped the hour) as any draw does, unless the owner's override says `claude`, as the
    sweep keeps an aged principal entry waiting while a fresh agy host stands (the landing review); so does one whose
    fallback's Claude build shape is off (_principal_fallback_on, the fix round)."""
    if brief_class == PRINCIPAL_CLASS and PREFLIGHT_LIMIT_WORDS not in str(why or "") and _principal_fallback_on():
        return True
    return claude_override()


def kept_step(primary, branch, weights, confidential, needs, pin, end, wall=None, brief_class=""):
    """(word, step, note) for a run of a step that already started on an arm (step_arm), or (None, step, note): no
    step's arm, or one that may not be kept, STEP the word saying why (`redrawn:…`) and NOTE the draw's line. WALL is
    vendor_wall's answer: no vendor arm is kept behind it, but a guarded repo's step whose run was already the arm's Opus
    fallback keeps that Opus."""
    found, fwhy = step_arm(primary, branch, fleet=not confidential)
    odds = weights
    weights = build_weights(weights)
    kept = arm_of(found["word"], shape=False) if found else None
    if not kept:
        return None, None, ("; the hosts ref, read in part (%s): no step's arm found" % fwhy) if fwhy else ""
    first = found["session"]
    if not weights[kept["coin"]]:
        # the owner's weight of 0 stops the kept arm as it stops a drawn one (`arm --repo` at the fire), a sized
        # brief's too: the step falls back to the coin, said in its row
        why = "its build provider is off now" if odds[kept["coin"]] else "weighs 0 now"
        return None, "redrawn:odds0", "; the step's arm %s (session %s) %s: a fresh coin" % (
            ARMS[kept["coin"]][0], first[:8], why)
    drawn = ARMS[kept["coin"]]
    if drawn[3] != "claude" and wall and not confidential and found["fallback"]:
        return fallback_word("%s:%d:%s:%d" % (drawn[0], kept["coin"], end.isoformat(), kept["forced"]), brief_class), "kept:" + first, \
            "; the step's arm, kept: %s's fallback %s, first started in session %s" % (
                drawn[0], _fallback_name(kept["coin"], brief_class), first[:8])
    if drawn[3] != "claude" and wall:
        return None, "redrawn:confidential", "; the step's arm %s may not run %s: a fresh coin" % (drawn[0], wall)
    name, note = drawn[0], ""
    if drawn[3] != "claude":
        host, fb, stranded = (None, "no road for %s in dispatch yet (run_vendor)" % drawn[3], False) \
            if not has_road(drawn[3], True) else builder_host(primary, AGENT_NEED[drawn[3]], needs, pin,
                                                                              **_principal_peers(brief_class))
        if stranded:
            fb = "%s (%s)" % (STRANDED_WHY, fb)
        if fb and has_road(drawn[3], True) and not stranded and not fallback_allowed(brief_class):
            note = " — the draw stands, no builder host fresh now (%s): it waits for one" % fb
        elif fb:
            fb_arm = _fallback_name(kept["coin"], brief_class)
            name, note = fb_arm, " — fallback to %s: %s" % (fb_arm, fb)
        else:
            note = " — builder host %s fresh" % host
    # the window's end as it reads now: the word's `until` is the window's, never the arm's
    return "%s:%d:%s:%d" % (name, kept["coin"], end.isoformat(), kept["forced"]), "kept:" + first, \
        "; the step's arm, kept: %s, first started in session %s on %s%s" % (drawn[0], first[:8], found.get("host") or "?", note)


def draw(primary, needs=(), pin="", brief_class="", origin="", branch="", fresh=False, room=None):
    """(word, step, why): the arm drawn for a build of this repo, as DISPATCH_ARM's word, and DISPATCH_ARM_STEP's (or
    None); None and why not. NEEDS and PIN are the run's own (dispatch's --needs and --pin): a vendor arm's builder host
    must meet them too, or it falls back. BRANCH: the step's arm is kept where one started (the header's "One arm per
    step"); FRESH (a --next) opens a new step, its own coin. ROOM: the agents the caller lets it draw
    (the queue's no_room_draw: those a host has room for now; stand_in_owed: those whose builders' rows do not all
    refuse the repo); every other agent's arms weigh 0, no step's arm is looked up (the caller did) and no
    builder host is asked for."""
    word, why = _draw(primary, needs, pin, brief_class, origin, branch, fresh, room)
    if isinstance(word, tuple):
        return word[0], word[1], why
    return word, None, why


def draw_odds(branch: str, brief_class: str) -> tuple:
    """(weights, text, key, None) a draw for a run of BRANCH, its brief of BRIEF_CLASS, rolls by: a bug fix's own odds
    (FIX_KEY) or builder-odds times the size's, and the key they are read from; (None, None, None, why) for no draw. A
    principal-worker brief rolls its own key alone, on a bug fix's branch too (class_fix)."""
    if brief_class == PRINCIPAL_CLASS:
        weights, swhy = size_odds(PRINCIPAL_CLASS)
        pkey = SIZE_KEYS[PRINCIPAL_CLASS]
        if not sum(weights):
            # no trailing why: draw_firm reads " gives every arm 0" at the end as the owner's firm word (the key read, or
            # its default, which is never all 0), so the sweep's owed re-draw runs today's builder rather than waiting
            return None, None, None, "builder rotation off: %s gives every arm 0" % pkey
        return weights, "%s, %s draws %s" % (swhy, PRINCIPAL_CLASS, ":".join(map(str, weights))), pkey, None
    weights, otext, owhy = _read_odds()
    if weights is None:
        # builder-odds that do not read turn the coin off for every run, a fix's included: dispatch's coin gate
        # (gpt_class) and helm's arm read say the same, so no reader grants a fix an arm the draw would not roll
        return None, None, None, "builder rotation off: %s" % owhy
    # a bug fix draws by FIX_KEY's weights alone where it is set (fix_weights): no builder-odds, no size key
    fix = fix_weights(branch)
    key = FIX_KEY if fix and fix[0] is not None else ODDS_KEY
    if key == FIX_KEY:
        weights, otext = fix[0], "%s (a fix: %s)" % (fix[1], FIX_KEY)
    elif fix:
        otext = "%s (%s: it draws as a build)" % (otext, fix[2])
    # A sized brief draws by its size's weights (sized_weights): never an arm the size weighs 0, so a forced coin of
    # it below is unforced; dispatch's arm_keep_gpt keeps such a word at fire
    base = sum(weights)
    if brief_class in SIZE_ODDS and key == ODDS_KEY:
        _, swhy = size_odds(brief_class)
        weights = sized_weights(weights, brief_class)
        otext = "%s, %s draws %s" % (otext, brief_class, ":".join(map(str, weights)))
        if swhy.endswith("SIZE_ODDS used"):
            otext = "%s (%s)" % (otext, swhy)
    if not sum(weights):
        if base and key == ODDS_KEY:
            # the size's own why (its key's live value, its default, or an unreadable value's SIZE_ODDS), never
            # builder-odds, which weighs some arm here
            return None, None, None, "builder rotation off: a %s brief draws 0 on every arm %s weighs (%s)" % (brief_class, ODDS_KEY, swhy)
        return None, None, None, "builder rotation off: %s gives every arm 0" % key
    return weights, otext, key, None


def _draw(primary, needs=(), pin="", brief_class="", origin="", branch="", fresh=False, room=None):
    end, why = rotation_window()
    if end is None:
        return None, why
    fenced, fields = rotation_gate(primary)
    if fenced:
        return None, "builder rotation fenced: %s — today's builder, no row" % fenced
    # a confidential scope's build never goes to another vendor's arm (the Argon design's G3 wall, "confidential
    # bytes to Google: 0", which leaned on this fence before scope-rotation let such a scope draw): those arms weigh
    # 0 for it, as a road-less arm does, so its odds stay the claude arms' (1:2:2 draws as 1:2)
    # A guarded repo's vendor arms weigh 0 too (vendor_wall): no builder takes it, so one drawn there would wait for good
    confidential = bool(fields.get("confidential"))
    if origin:
        return None, "builder rotation fenced: an origin marker — today's builder, no row"
    weights, otext, key, off = draw_odds(branch, brief_class)
    if weights is None:
        return None, off
    rolled = road_weights(weights, True)
    wall = vendor_wall(primary, confidential)
    if wall:
        roads = sum(rolled)
        rolled = tuple(w if ARMS[i][3] == "claude" else 0 for i, w in enumerate(rolled))
        if not confidential and not common.split_builder_row(pin)[1]:
            # said on the draw's line, and `draw` prints `stranded` by it: a typed codex or agy need goes too, or the
            # Claude run would wait for a builder row that may not take it. Never under a pin to a builder row, which
            # starts no Claude run (as `fresh` reads it)
            why = "%s; %s (%s), so no vendor arm is drawn" % (
                why, STRANDED_WHY, "guarded" if wall == GUARDED else "its guarded list does not read")
        if roads and not sum(rolled) and not confidential:
            build_weights([int(a[3] == "claude") for a in ARMS])   # today's builder is Claude: GateOff where it is off
            return None, "%s; builder rotation off: %s%s" % (why, key, WALLED_ALL % wall)
    # Judge disabled providers against the eligible roll: a confidential draw cannot borrow an enabled vendor
    # outside its fence and then fall through to today's (disabled Claude) builder with no arm.
    weighed = sum(rolled)
    rolled = build_weights(rolled)
    if not sum(rolled):
        if weighed:
            return None, "builder rotation off:" + ROTATION_OFF_DISABLED
        return None, "builder rotation off: %s weighs only arms with no road in dispatch yet" % key
    weights = build_weights(weights)   # forced coins and retained arms must respect the same provider switches
    if room is not None:
        rolled, weights = (tuple(w if ARMS[i][3] in room else 0 for i, w in enumerate(ws)) for ws in (rolled, weights))
        if not sum(rolled):
            return None, "no arm with room weighs anything (%s; room: %s)" % (otext, ", ".join(sorted(room)) or "none")
    # work-sizing S4 (R6): a draining plan's vendor multiplier is never applied to builder weights; the draw keeps the
    # owner's odds and tier-word SIZE_ODDS under every weekly reading.
    step, said = ("new", "; a --next: a new step, its own coin") if fresh else (None, "")
    if branch and not fresh and room is None:
        # one arm per step: a run of a step that already started on an arm runs that arm again, never a fresh coin.
        # A confidential scope's rows never leave its host (shippable), so its step is read from this host's alone
        kword, step, said = kept_step(primary, branch, weights, confidential, needs, pin, end, wall, brief_class)
        if kword:
            return (kword, step), why + said
    forced = os.environ.get("DISPATCH_COIN")
    forced = forced if forced in [str(i) for i in range(len(ARMS))] else None
    if forced and not weights[int(forced)]:
        forced = None  # even a test pin cannot draw an arm the owner's odds weigh 0 (a road-less one it may: its fallback)
    coin = int(forced) if forced else coin_of(random.SystemRandom().randrange(sum(rolled)), rolled)
    name, agent, note = ARMS[coin][0], ARMS[coin][3], ""
    if agent != "claude" and room is not None:
        note = " — room for %s now" % agent
    elif agent != "claude":
        host, fb, stranded = (None, "%s never runs on %s" % (wall, agent), False) if wall \
            else (None, "no road for %s in dispatch yet (run_vendor)" % agent, False) if not has_road(agent, True) \
            else builder_host(primary, AGENT_NEED[agent], needs, pin, **_principal_peers(brief_class))
        if stranded:
            fb = "%s (%s)" % (STRANDED_WHY, fb)
        if fb and has_road(agent, True) and not wall and not stranded and not fallback_allowed(brief_class):
            # the draw stands: no fresh builder host now is a wait for one, never Opus in its place (OVERRIDE_KEY);
            # a repo no builder host may claim (stranded) has no host to wait for, so it falls back (vendor-draw-carry)
            note = " — the draw stands, no builder host fresh now (%s): it waits for one" % fb
        elif fb:
            fb_arm = _fallback_name(coin, brief_class)
            name, note = fb_arm, " — fallback to %s: %s" % (fb_arm, fb)
        else:
            note = " — builder host %s fresh" % host
    return ("%s:%d:%s:%d" % (name, coin, end.isoformat(), bool(forced)), step), "%s; odds %s; coin %d: %s%s%s%s" % (
        why, otext, coin, ARMS[coin][0], " (forced)" if forced else "", note, said)


def arm_of(word, *, shape=True):
    """The record's `arm` for a word, or None for one that does not read. Its coin is its arm's, or a vendor arm's coin
    under opus-high (or coin 10 under opus-xhigh, principal-worker's fallback): the fallback, drawn there and run as
    Opus (`fallback`, true). shape=False reads identity only, so history remains readable after a provider is disabled."""
    w = word or ""
    if not WORD_RE.fullmatch(w):
        return None
    name, coin, until, forced = w.split(":")
    coin = int(coin)
    fallback = ARMS[coin][0] != name
    if fallback and (ARMS[coin][3] == "claude" or (name != ARMS[0][0] and (name != ARMS[9][0] or coin != 10))):
        return None
    try:
        datetime.date.fromisoformat(until)
    except ValueError:
        return None
    run = (ARMS[9] if name == ARMS[9][0] else ARMS[0]) if fallback else ARMS[coin]
    out = {"name": run[0], "coin": coin, "until": until, "forced": forced == "1", "agent": run[3]}
    if fallback:
        out["fallback"] = True
    if not shape:
        return out
    gate = role_gate()
    shape = gate.resolve_role("vendor.build", run[3], table=gate.module_table("wharf-runs", Path(HERE).parent),
                              arm=run[0], installed=lambda p: True, limits=lambda p: True)
    if shape is None:
        raise gate.GateOff("vendor.build is off")
    if shape["provider"] != run[3]:
        raise gate.GateError("vendor.build: an arm's provider identity cannot change")
    out.update(model=shape["model"], effort=shape["effort"])
    return out


def word_of(arm):
    return "%s:%d:%s:%d" % (arm["name"], arm["coin"], arm["until"], bool(arm["forced"]))


def fallback_word(word, brief_class=""):
    """The Opus word in place of a vendor arm's word (the draw's, the fire's and the queue's re-draw), else None:
    opus-xhigh for a principal-worker's Neon xhigh draw, opus-high for every other."""
    arm = arm_of(word, shape=False)   # identity only: the fallback is wanted most when the vendor's shape is off
    if not arm or arm["agent"] == "claude":
        return None
    return word_of(dict(arm, name=_fallback_name(arm["coin"], brief_class)))


def need_of(word):
    """The feature a host must declare to run WORD's arm, or None (a claude arm, a fallback, a word that does not read)."""
    arm = arm_of(word, shape=False)
    return AGENT_NEED.get(arm["agent"]) if arm else None


@contextlib.contextmanager
def rotation_lock():
    os.makedirs(LOGS, exist_ok=True)
    with open(os.path.join(LOGS, ROTATION_LOG + ".lock"), "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            yield os.path.join(LOGS, ROTATION_LOG)
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def publish():
    """This host's rows onto the hosts ref (`dispatch-queue rotation put`), detached: a row a peer's draw must read (a
    step's arm), never waited for. BUILDERCOIN_PUBLISH=off skips it and `wait` waits (the tests); the sweep puts them
    again whatever this did."""
    how = os.environ.get("BUILDERCOIN_PUBLISH", "")
    if how == "off":
        return
    cmd = [sys.executable, os.path.join(HERE, "dispatch-queue"), "rotation", "put"]
    try:
        if how == "wait":
            subprocess.run(cmd, capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
        else:
            subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
    except (OSError, subprocess.TimeoutExpired):
        pass


def run_links(repo, session):
    """runwhy's session_links: the work SESSION's own run record holds, whichever road writes its row (the watcher, a vendor
    end), and its fix round; {} where that cannot say, since a stamp never costs the row."""
    try:
        return common.load_source("coin_runwhy", os.path.join(HERE, "runwhy.py")).session_links(repo, session)
    except Exception as e:  # noqa: BLE001  # cq: broad-except a stamp never costs the row
        print("buildercoin: the run's work was not read (%s)" % type(e).__name__, file=sys.stderr)
        return {}


def write_row(arm, a):
    """One row for the run, or why none: the fence asked again here, as autofinish-run's rotation_row does. A.started:
    "1" the run turned busy (dispatch-rc's watcher, which writes the row once it knows; a vendor end row, written after a
    turn), "0" it never did (the start wait passed, or claude ended first): `never_started` true, a row trim drops and
    no step keeps; "" not known (a headless run's row, written at its start). A.step: the word's DISPATCH_ARM_STEP; with
    none, a carried word (helm's retry, a requeue) is judged here: kept when the step's arm (this host's rows, the hosts
    ref's last fetch) is it."""
    fenced, scope = rotation_gate(a.repo)
    if fenced:
        return "no builder row: %s" % fenced
    fw = class_fix(a.branch, a.brief)
    fixed = bool(fw and fw[0] is not None)   # a fix drawn by FIX_KEY: its odds are that key's, never sized
    odds = fw[0] if fixed else read_odds()[0]
    odds = road_weights(odds, True) if odds else odds   # the odds the draw rolled by: a road-less arm weighs 0
    fix, issue = fix_of(a.branch)
    never = {"1": False, "0": True}.get(str(getattr(a, "started", "") or ""))
    step = str(getattr(a, "step", "") or "")
    step = step if STEP_RE.fullmatch(step) else ""
    kept_from = step[len("kept:"):] if step.startswith("kept:") else None
    if not step and never is not True:
        found, _ = step_arm(os.path.realpath(a.repo), a.branch, fleet=not scope.get("confidential"), cached=True)
        # the coin drawn: a fallback's word is its vendor's (row_word), so the coin alone tells the step's arm
        if found and found["session"] != a.session and int(found["word"].split(":")[1]) == arm["coin"]:
            kept_from = found["session"]
    row = {"ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "host": os.environ.get("DISPATCH_HOST") or common.host_name(),
           "repo": os.path.basename(a.repo), "primary": a.repo, "branch": a.branch, "topic": a.topic,
           "session": a.session, "account": a.account or None, "queue": a.queue or None,
           "arm": arm["name"], "coin": arm["coin"], "forced": arm["forced"], "model": arm["model"],
           "effort": arm["effort"], "until": arm["until"], "brief_class": a.brief or None,   # never `brief`: a run record's `brief` is a path
           # the agent that ran it, and the arm the coin drew: another than `arm` only on a fallback (Opus in a vendor
           # arm's place, no builder host fresh or no road for it; trim keeps those out of the vendor arm's rows)
           "agent": arm["agent"], "drawn": ARMS[arm["coin"]][0], "fallback": bool(arm.get("fallback")),
           # the odds as this host reads them now (the word does not carry the draw's): `o:s:a` since S3 of the Argon
           # doc, `n/d` (Sonnet in d) before it — odds_of reads both; a word drawn before a change and fired after it
           # says the new odds. None when the limit does not read here
           "odds": odds_text(odds) if odds else None,
           # a sized brief's weights (odds times its size's, size_odds; principal-worker's own) as this host reads them at
           # the row, as `odds` is: a word drawn before a change says the new weights; the confidential filter is not applied
           "sized_odds": (odds_text(road_weights(sized_weights(odds, a.brief), True) if a.brief == PRINCIPAL_CLASS
                                    else sized_weights(odds, a.brief))
                          if a.brief in SIZE_ODDS and (odds or a.brief == PRINCIPAL_CLASS) and not fixed else None),
           # a bug fix (autofinish's fix_branch, the size cap's rule) and its issue number, whatever odds drew it, so a
           # fix's arms can be told apart (fix-odds S1); null where that rule does not load here
           "fix": fix, "issue": issue,
           # the scope that let it rotate, and whether it is confidential: trim counts such a row in its arm
           # tallies only, never naming it (trimlib's collect_fence)
           "scope": scope.get("scope"), "confidential": bool(scope.get("confidential")),
           # whether the run started (the watcher's word), and the step: `kept` from the step's first started session,
           # `new` (a --next), `redrawn` and why (the step's arm weighed 0 now, …); null where not known or none
           "never_started": never, "kept_from": kept_from,
           "kept_why": step[len("redrawn:"):] if step.startswith("redrawn:") else None,
           "step": "new" if step == "new" else "kept" if kept_from else "redrawn" if step.startswith("redrawn:") else None}
    row.update(run_links(a.repo, a.session))
    end = getattr(a, "end", None)
    if end:
        if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", str(end.get("tip") or "")):
            row["build_tip"] = end["tip"]   # work-sizing S10: the commit this build ended on
        # `started` beside `ended` (run-vendor's state holds both, epoch seconds): trim reads a vendor landing's wall
        # from the end row alone once the run's record has expired (since framework-overhead S1); the row's own `ts` is its end
        row.update({k: end.get(k) for k in ("conversation", "cost", "overhead_cost", "turns", "rounds", "outcome", "started",
                                            "initial", "ended", "last_answer", "stopped", "turn_started_at")})
        if end.get("remedied_by"):
            # park-prevention S3 (R11): the Claude remedy run (`<code>:<session>`) the step took before this arm's run
            row["remedied_by"] = str(end["remedied_by"])[:80]
        rmodel = end.get("review_model")
        if not isinstance(rmodel, str) or not rmodel:
            efforts = end.get("review_efforts")
            models = {r["model"] for r in (efforts.values() if isinstance(efforts, dict) else ())
                      if isinstance(r, dict) and r.get("cli") != row.get("agent") and isinstance(r.get("model"), str) and r["model"]}
            rmodel = next(iter(models)) if len(models) == 1 else None
        if rmodel:
            row["review_model"] = rmodel
    row["arm_source"] = "fallback" if arm.get("fallback") else ("pinned" if arm["forced"] else "coin")
    with rotation_lock() as path:
        with open(path, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    publish()
    return None


# What of a row leaves its host on the hosts ref (shippable): what step_of and helm's starved card read, an allowlist (a field added to a row
# later stays here until named). Never the account, the queue, the topic, the scope or the odds; `primary` goes as the
# registry key, never a path
SHIP_KEYS = ("ts", "host", "repo", "primary", "branch", "session", "arm", "coin", "forced", "until", "fallback",
             "never_started", "turn_started_at", "kept_from", "step")
SHIP_DAYS = 30       # a row older than this stays here: a step's runs lie days apart, not months
SHIP_MAX = 2000      # rows, the newest: a host's copy stays well under the ref's bound (dispatch-queue's ROT_MAX)


def turned_at(r: dict) -> float:
    """When R's run last began a turn, in epoch seconds: its mark, else the row's own time (a Claude row carries no mark; a
    vendor row's own time is its run's end), else 0."""
    try:
        return float(r.get("turn_started_at") or datetime.datetime.fromisoformat(str(r.get("ts")).replace("Z", "+00:00")).timestamp())
    except (TypeError, ValueError, OverflowError):
        return 0.0


def began_turn(r: dict) -> bool:
    """Whether R's run began a turn: a vendor row by its mark, a row with no mark (a Claude one) by its start."""
    return r.get("never_started") is not True and bool(r.get("turn_started_at", True))


def step_rows(rows, ships=lambda r: True):
    """Of ROWS, those a step's lookup reads (step_of): per repo and branch, newest first, every row down to and including
    the newest started one, or a never-started `new` one, which ends the walk; the older ones decide nothing. So a host's
    copy holds a row or two a branch, never its whole history, and a put pushes a small blob. Each arm's row with
    the newest turn (turned_at) stays too, one an arm: a later step on its branch would hide it from helm's starved card.
    That one is picked among the rows SHIPS passes (shippable's fence), so a row that stays here hides no open turn; the
    walk is not. It goes without its branch and session, so no lookup reads it as a step's: the row that decides its
    branch may be a fenced one that stays."""
    by, out, turned = {}, [], {}
    for r in rows:
        by.setdefault((str(r.get("primary") or r.get("repo") or ""), str(r.get("branch") or "")), []).append(r)
    for rs in by.values():
        for r in reversed(sorted(rs, key=lambda r: str(r.get("ts") or ""))):
            out.append(r)
            if r.get("never_started") is True and r.get("step") != "new":
                continue
            break
    for r in sorted(rows, key=turned_at):
        if began_turn(r) and ships(r):
            turned[str(r.get("arm"))] = r
    out += [{k: v for k, v in r.items() if k not in ("branch", "session", "kept_from", "step")}
            for r in turned.values() if not any(r is o for o in out)]
    return sorted(out, key=lambda r: str(r.get("ts") or ""))


def shippable(today=None):
    """(payload, why): this host's builder rows as they may leave it for the hosts ref, or None and why none may. One
    registry read judges every row (a torn one: none leaves, the ref keeps the last copy). A row whose repo the coins
    fence now (no scope, `rotation: false`) stays here, counted as `unsafe`; a confidential scope's row (the row says
    so, or the registry does now) stays too, counted, never named; an open row goes with SHIP_KEYS alone, its `primary`
    the registry key (a repo outside the projects folder goes by its name alone). `kept_turns` says when an arm last began
    a turn in a row that stays, where that is newer than its open ones: the arm and the time alone, so helm's starved
    card reads no working arm as one that never started."""
    reg, bad = common.read_registry()
    if bad:
        return None, "the scope registry does not read, so no row can be told safe"
    rule = getattr(common, "scope_rotates", None)
    if rule is None:
        return None, "the core has no scope_rotates (older than scope-rotation)"
    cutoff = ((today or datetime.date.today()) - datetime.timedelta(days=SHIP_DAYS)).isoformat()
    rows, kept, judged = [], {"confidential": 0, "unsafe": 0}, {}

    def held(r):
        """Why R stays here (a key of `kept`), or None."""
        p = r.get("primary")
        if not isinstance(p, str) or not p.startswith("/"):
            return "unsafe"
        if p not in judged:
            judged[p] = rule(p, reg)
        ok, _, fields = judged[p]
        if not ok:
            return "unsafe"
        return "confidential" if fields.get("confidential") or r.get("confidential") not in (False, None) else None

    recent = [x for x in local_rows() if str(x.get("ts") or "") >= cutoff]
    names = {a[0] for a in ARMS}
    turns = {True: {}, False: {}}   # by whether the row stays: {arm: its newest turn}
    for r in recent:
        if began_turn(r) and r.get("arm") in names:
            of = turns[bool(held(r))]
            of[r["arm"]] = max(of.get(r["arm"], 0), turned_at(r))
    for r in step_rows(recent, lambda r: not held(r))[-SHIP_MAX:]:
        why = held(r)
        if why:
            kept[why] += 1
            continue
        p = r["primary"]
        out = {k: r[k] for k in SHIP_KEYS if k in r}
        key = common.repo_key(p)
        out["primary"] = key if key and not str(key).startswith("/") else None
        out["repo"] = os.path.basename(p.rstrip("/"))
        rows.append(out)
    return {"host": os.environ.get("DISPATCH_HOST") or common.host_name(), "rows": rows, "kept_here": kept,
            "kept_turns": {a: at for a, at in turns[True].items() if at > turns[False].get(a, 0)}}, None


def _arm_odds(arm: dict, brief_class: str, branch: str = "") -> tuple:
    """(weights, refusal_text, owed) for `arm --repo` at fire time: principal-worker reads its own key alone, a bug fix
    on BRANCH FIX_KEY's where that is in force. `owed` marks a weight of 0 the owner's odds give the drawn arm now
    (ARM_OWED: the sweep re-draws it). A value that does not read is not owed here: main() returns 1 off a builder row,
    and on one 5 (its own unreadable copy) or 4 (a malformed value). A principal-worker key that does not read is
    SIZE_ODDS, never a refusal."""
    if brief_class == PRINCIPAL_CLASS:
        # the draw's own reader (size_odds): a key that does not read falls back to SIZE_ODDS here as at the draw, so a
        # word drawn on those weights is never dropped at fire (the landing review)
        w, why = size_odds(PRINCIPAL_CLASS)
        if not w[arm["coin"]]:
            return None, "%s gives %s 0 now" % (why, ARMS[arm["coin"]][0]), True
        return w, None, False
    w, _, why = _read_odds()
    if w is None:   # the coin is off for a fix too (_draw, judged_odds): asked before the fix's own key
        return None, "builder odds: %s" % why, False
    # A bug fix drawn by FIX_KEY (fix_weights) is judged by that key alone, every weight of it written by someone:
    # an arm it weighs above 0 is kept though builder-odds or the size key weighs it 0, and its 0 stops the word.
    # Unset, malformed or absent here, builder-odds judges the fix as it judges a build: a builder row whose copy
    # of the key is missing hands the word back owed, and the owner's host puts it back on its own keys (judged_odds)
    fw = fix_weights(branch)
    if fw and fw[0] is not None:
        w, _, why = fw
    elif fw:
        why = "%s; %s" % (why, fw[2])
    if not w[arm["coin"]] and not why.startswith("%s's default " % ODDS_KEY):
        unread = fix_unread(branch) if builder_row() else None
        if unread:   # the row's own copy or checkout fails: its host's failure, as builder-odds' above
            return None, "builder odds: %s" % unread, False
        return None, "%s gives %s 0 now" % (why, ARMS[arm["coin"]][0]), True
    return w, None, False


def main(argv):
    try:
        return _main(argv)
    except role_gate().GateOff as ex:
        print("buildercoin.py: %s" % ex)
        return ARM_OFF if argv[:1] == ["arm"] else ARM_OWED
    except role_gate().GateError as ex:
        if argv[:1] != ["arm"] or not any(x.split("=")[0] == "--repo" for x in argv):
            raise
        # at fire: a role table that is torn, or older than the drawn arm, is no word about the vendor. On a builder row
        # it is the row's own copy, its host's failure as an unreadable odds copy is; elsewhere "could not tell"
        print("the build role table does not answer: %s" % ex)
        return ARM_UNREAD if builder_row() else 1


def _main(argv):  # cq: long-function one argparse table naming every verb
    ap = argparse.ArgumentParser(prog="buildercoin.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("draw"); d.add_argument("repo"); d.add_argument("--needs", default=""); d.add_argument("--pin", default="")
    d.add_argument("--brief-class", default=""); d.add_argument("--origin", default="")
    d.add_argument("--branch", default=""); d.add_argument("--fresh", action="store_true")
    w = sub.add_parser("arm"); w.add_argument("word"); w.add_argument("--repo", default="")
    w.add_argument("--brief-class", default="")   # the class the word's draw was sized by; dispatch passes it, nothing reads it since the steer left the draw
    w.add_argument("--branch", default="")   # fix-odds S1: a bug fix's word is judged by FIX_KEY's weights (fix_weights)
    r = sub.add_parser("row"); r.add_argument("word")
    for k in ("--repo", "--branch", "--topic", "--session"):
        r.add_argument(k, required=True)
    r.add_argument("--account", default=""); r.add_argument("--queue", default="")
    r.add_argument("--brief", default="")   # no choices: a class this list lacks must not lose the row (dispatch's || true)
    r.add_argument("--started", default="", choices=("", "0", "1")); r.add_argument("--step", default="")
    # the run's own shape (its record's arm): a row of a run that really ran never depends on today's table
    r.add_argument("--model", default=""); r.add_argument("--effort", default="")
    st = sub.add_parser("step"); st.add_argument("repo"); st.add_argument("branch")
    st.add_argument("--local", dest="here_only", action="store_true")
    sub.add_parser("shippable"); sub.add_parser("step-grammar")
    sub.add_parser("specced"); sub.add_parser("rotates"); sub.add_parser("grammar")
    od = sub.add_parser("odds"); og = od.add_mutually_exclusive_group()
    og.add_argument("--size", choices=sorted(SIZE_KEYS)); og.add_argument("--fix", action="store_true")
    ov = sub.add_parser("override"); ov.add_argument("--brief-class", default="")
    ov.add_argument("--why", default="")   # dispatch's pre-flight verdict: a login's usage limit waits (fallback_allowed)
    for flag in ("--repo", "--needs", "--here"):   # a principal pre-flight's host: a fresh sibling keeps the draw (peer_builder)
        ov.add_argument(flag, default="")
    sub.add_parser("steer")
    n = sub.add_parser("need"); n.add_argument("word")
    provider = sub.add_parser("provider"); provider.add_argument("name", choices=("claude", "codex", "antigravity"))
    fb = sub.add_parser("fallback"); fb.add_argument("word"); fb.add_argument("--brief-class", default="")
    k = sub.add_parser("keeps"); k.add_argument("word"); k.add_argument("size"); k.add_argument("--branch", default="")
    a = ap.parse_args(argv)
    if a.cmd == "grammar":
        print(WORD_GRAMMAR)
        return 0
    if a.cmd == "step-grammar":
        print(STEP_GRAMMAR)
        return 0
    if a.cmd == "step":
        found, why = step_arm(os.path.realpath(a.repo), a.branch, fleet=not a.here_only)
        print(json.dumps({"step": found, "why": why}, sort_keys=True))
        return 0
    if a.cmd == "shippable":
        # what `dispatch-queue rotation put` sends: exit 3 and why when nothing may leave (never 1: a crash)
        payload, why = shippable()
        if payload is None:
            print("buildercoin.py: %s" % why, file=sys.stderr)
            return 3
        print(json.dumps(payload, sort_keys=True))
        return 0
    if a.cmd == "override":
        allowed = fallback_allowed(a.brief_class, a.why)
        if allowed and not claude_override() and peer_builder(a.brief_class, a.why, a.repo, a.needs, a.here):
            allowed = False
        print("claude" if allowed else "none")
        return 0
    if a.cmd == "steer":
        w, mode, why = steer_weights()
        print(json.dumps({"mode": mode, "weights": w, "why": why}, sort_keys=True))
        return 0
    if a.cmd == "odds":
        # `regatta limit`'s trial read: the value back as the draw reads it, or exit 2, refused (never 1: a crash).
        # --fix: FIX_KEY's value in force, `none` where it is unset (a fix then draws as a build)
        if a.fix:
            w, text, why, unread = fix_odds()
            if unread:
                print("buildercoin.py: %s" % why, file=sys.stderr)
                return 2
            print(text if w is not None else FIX_UNSET)
            if w is None:
                print("buildercoin.py: %s" % why, file=sys.stderr)
            return 0
        w, text, why = _read_odds(SIZE_KEYS[a.size], size_default(a.size)) if a.size else _read_odds()
        if w is None:
            print("buildercoin.py: %s" % why, file=sys.stderr)
            return 2
        if a.size == PRINCIPAL_CLASS:
            # size_odds reads every other arm as 0 for this class, so a weight on one would be accepted here and never
            # rolled at the draw (principal-draw's landing review): refused, so `regatta limit set` refuses the write
            off = [ARMS[i][0] for i, x in enumerate(w) if x and ARMS[i][0] not in PRINCIPAL_ARMS]
            if off:
                print("buildercoin.py: %s weighs only %s, not %s" % (
                    SIZE_KEYS[a.size], " and ".join(PRINCIPAL_ARMS), ", ".join(off)), file=sys.stderr)
                return 2
        print(text)
        return 0
    if a.cmd == "specced":
        return 0 if specced(sys.stdin.read()) else 1
    if a.cmd == "rotates":
        c = rotates(sys.stdin.read())
        if c:
            print(c)
        return 0 if c else 1
    if a.cmd == "draw":
        word, step, why = draw(os.path.realpath(a.repo), [n.strip().lower() for n in a.needs.split(",") if n.strip()],
                               a.pin.strip().lower(), a.brief_class, a.origin, a.branch.strip(), a.fresh)
        if word:
            print(word)
            if step:
                print(step)   # the second line: DISPATCH_ARM_STEP's word
        if STRANDED_WHY in why:
            print("stranded")   # the last: dispatch takes the run's typed vendor needs off with the arm
        # with no key file the start is unchanged, said nothing (the finisher's `arm=off` rule)
        if word or "no %s" % ROTATION_KEY not in why:
            print(why, file=sys.stderr)
        return 0
    if a.cmd == "provider":
        gate = role_gate()
        row = gate.resolve_role("vendor.build", a.name, table=gate.module_table("wharf-runs", Path(HERE).parent),
                                installed=lambda p: p == a.name, limits=lambda p: True)
        if row is None:
            raise gate.GateOff("vendor.build is off")
        print(json.dumps(row))
        return 0
    # Size membership is an identity check. The fire-time `arm --repo` owns provider eligibility and ARM_OWED.
    arm = arm_of(a.word, shape=a.cmd not in ("keeps", "row", "fallback"))
    if arm is None:
        print("buildercoin.py: %r is no builder arm" % a.word, file=sys.stderr)
        return 1
    if a.cmd == "arm":
        if a.repo:
            # at fire time: the switch and its end stop a word drawn before them, and a repo fenced since the draw
            # runs today's builder with no arm, so its run, record, row and log agree. The exit says how sure the drop
            # is (dispatch's arm_redraw, the logbook's disabled-arm-strikes): ARM_DEAD (3) for the owner's word read
            # whole (the switch read and ended or absent, a fence a registry that read and walked gives: dispatch hands
            # the claimed entry back with no arm, no strike), ARM_OWED (4) for a weight of 0 the owner wrote (the entry
            # waits, its word kept, for the sweep's re-draw on the owner's odds), and 1 for "could not tell" (off a
            # builder row an unreadable key or registry, anywhere a crash: the word kept, the draw-stands road;
            # traps-dispatch, a probe's refuse exit is never 1). A builder row's switch and odds may be copies made at make or live layers older
            # than the owner's newest word, and every claimer of a vendor arm's entry is a builder row (only it has the
            # vendor's feature): there a switch read ended or absent and a written 0 are ARM_OWED, the entry handed to
            # the owner's host's sweep with no strike, which judges them on its own keys (owed_redraw_op, draw_firm).
            # On a builder row a "could not tell" is split too: its own unreadable copy is ARM_UNREAD (5, the row's
            # host failure in dispatch), a malformed value the owner wrote ARM_OWED; off a builder row both stay 1.
            # (An unread FIX_KEY off a builder row is neither: builder-odds judge the word, so their written 0 is ARM_OWED.)
            builder = builder_row()
            end, why = rotation_window()
            if end is None:
                print(why)
                if why.startswith(("builder rotation off: it ended", "builder rotation off: no ")):
                    return ARM_OWED if builder else ARM_DEAD
                if not builder:
                    return 1
                # an I/O failure is the row's own copy; bytes that do not decode are the owner's, which builder-host
                # make copies raw (common's _config_file: "not UTF-8"), so every in-sync row says the same: owed
                unread = why.startswith("builder rotation off: %s unreadable" % ROTATION_KEY)
                return ARM_UNREAD if unread and not why.endswith("(not UTF-8)") else ARM_OWED
            fenced, fields, firm = fence_verdict(os.path.realpath(a.repo))
            if fenced:
                print("fenced: %s" % fenced)
                # a builder row's registry is a copy too (builder-host's rewritten one), which may lag the owner's: its
                # firm fence is owed to the owner's host, judged there on its own registry (draw_firm)
                if firm:
                    return ARM_OWED if builder else ARM_DEAD
                if not builder:
                    return 1
                return ARM_UNREAD if fenced.startswith(ROW_LOCAL_FENCES) else ARM_OWED
            if datetime.date.fromisoformat(arm["until"]) < datetime.date.today():
                # the word's `until` is the window's, never the arm's (kept_step): while the switch runs on, a word drawn
                # under an earlier end fires re-dated to the window's, its arm and its forced mark kept, never dropped
                print("buildercoin.py: %s drawn under a window that ended %s: re-dated to %s" % (
                    word_of(arm), arm["until"], end.isoformat()), file=sys.stderr)
                arm = dict(arm, until=end.isoformat())
            # the odds again: the owner's weight of 0 for the drawn arm stops a word drawn before it, as the switch does.
            # Only a value someone wrote speaks for the owner: a host with no value (a builder row holds none) reads the
            # built-in default, whose 0 for Argon (carbon-arm; again since google-models D1-B moved its weight to Hydrogen) would refuse
            # every argon-high word drawn before it, and with draw-override `none` hand it back to the queue on every claim, for
            # good (carbon-arm's landing review). This exemption is what keeps them: a default 0 never drops a carried word.
            w, bad, owed = _arm_odds(arm, a.brief_class, a.branch)
            if w is None:
                print(bad)
                if owed:
                    return ARM_OWED
                if not builder:
                    return 1
                # a builder row's own unreadable copy is the row's fault (ARM_UNREAD); a malformed value the owner wrote is owed
                return ARM_UNREAD if bad.startswith(tuple("builder odds: " + x for x in (
                    "%s unreadable" % ODDS_KEY, "%s unreadable" % FIX_KEY, FIX_UNTOLD))) else ARM_OWED
            # the fire-time pre-flight: a vendor arm with no road in this dispatch runs as its Opus fallback, recorded so
            # (never the draw's DISPATCH_COIN_ROADS: dispatch would start `claude` on another vendor's model)
            # and a confidential scope's never leaves for another vendor (G3), whatever word it carries
            if arm["agent"] != "claude" and (not has_road(arm["agent"]) or fields.get("confidential")):
                arm = arm_of(fallback_word(word_of(arm), a.brief_class))
            elif a.brief_class == PRINCIPAL_CLASS and arm.get("fallback") and arm["coin"] == 10 and arm["name"] != ARMS[9][0]:
                # a queue re-draw or vendor-fallback wrote opus-high:10 without knowing the brief's tier: a principal
                # fallback runs Opus xhigh, never Opus high
                arm = arm_of(word_of(dict(arm, name=ARMS[9][0])))
            elif a.brief_class != PRINCIPAL_CLASS and arm.get("fallback") and arm["coin"] == 10 and arm["name"] == ARMS[9][0]:
                # the mirror: principal's own fallback word on a brief no longer principal runs that class's Opus
                # fallback, Opus high, never the principal tier's xhigh (the fix round)
                arm = arm_of(word_of(dict(arm, name=ARMS[0][0])))
        print(arm["model"], arm["effort"], word_of(arm), json.dumps(arm, separators=(",", ":")))
        return 0
    if a.cmd == "keeps":
        # dispatch's arm_keep_gpt: exit 0 when a word drawn for a brief of this GPT size stays on its coin; a bug fix's
        # (--branch) drawn by FIX_KEY stays where that key weighs its arm, whatever the size key says
        fw = class_fix(a.branch, a.size)
        if fw and fw[0] is not None:
            if fw[0][arm["coin"]] > 0:
                return 0
            print("%s gives %s 0 now" % (fw[2], ARMS[arm["coin"]][0]))   # dispatch's arm_apply says it
            return 1
        return 0 if sized_keeps(arm["coin"], a.size) else 1
    if a.cmd == "need":
        print(need_of(a.word) or "")
        return 0
    if a.cmd == "fallback":
        print(fallback_word(a.word, a.brief_class) or a.word)
        return 0
    if a.model and a.effort:
        arm.update(model=a.model, effort=a.effort)
    else:
        try:   # an older caller passes no shape: today's table's, or none where its shape is off now
            arm = arm_of(a.word) or arm
        except role_gate().GateOff:
            arm.update(model=None, effort=None)
    a.repo = os.path.realpath(a.repo)
    why = write_row(arm, a)
    if why:
        print(why, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
