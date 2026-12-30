"""The doc watch (bin/doc_watch.py, confidential-doc-watch): keel's Team pages and who may open them, one guarded
Decide card per page open beyond its Team; silence (a span, for good) and hide outlive restarts, and a change of
audience raises the page again; the watch never deploys, shares or deletes. A stub keel, nothing leaves the machine."""
import argparse
import contextlib
import importlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1]
ROOT = MODULE.parents[1]
SANDBOX = tempfile.TemporaryDirectory(prefix="doc-watch-")
T = Path(SANDBOX.name)
ENV = patch.dict(os.environ, {
    "HOME": str(T / "user"), "REGATTA_CONFIG": str(T / "config"),
    "REGATTA_HOME": str(ROOT), "CLAUDE_REPOS_JSON": str(T / "repos.json"),
    "PLANS_DIR": str(T / "plans"), "MEMO_STATE_DIR": str(T / "memo"),
    "STALLS_LOG": str(T / "stalls.jsonl"), "ASK_CACHE_DIR": str(T / "cache"),
    "PLAN_HOST": "testhost", "PLAN_NO_RENDER": "1", "PLAN_NO_GH": "1",
    "PLAN_NO_DEPLOY": "1", "ASK_NO_KEY_FILES": "1", "ASK_LISTEN_PARENT": "none",
    "HELM_DOC_WATCH_KEEL": str(T / "keel"), "HELM_DOC_WATCH_EVERY": "1800", "TZ": "UTC",
    "STALLS_SSH": str(T / "ssh"), "STALLS_PEERS": "",
})
ENV.start()
import time as _time  # noqa: E402
_time.tzset()
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_doc_watch.py")
(T / "config/regatta").mkdir(parents=True)
(T / "config/regatta/guarded").write_text("")
(T / "config/helm").mkdir()
(T / "config/helm/board-guarded").write_text("strip\n")   # Alex reads the board too: guarded cards strip (helmlib.board_strips)
(T / "repos.json").write_text('{"scopes": {}}')
(T / "user").mkdir()
# the stub keel: prints rows.json as `sheep watch --json` does, and logs every argv it was given
(T / "keel").write_text('''import json, os, sys
T = os.path.dirname(os.path.abspath(__file__))
open(os.path.join(T, "calls.log"), "a").write(json.dumps(sys.argv[1:]) + "\\n")
print("a warning line first")
print(open(os.path.join(T, "rows.json")).read().strip())
''')
# the stub ssh: `ssh -o … -o … <alias> python3 -` runs the script on stdin with the alias's own cache dir, as the
# far host's login would; an alias named `down` answers as a host asleep does
(T / "ssh").write_text('''#!/bin/sh
while [ "$1" = -o ]; do shift 2; done
alias="$1"; shift
[ "$alias" = down ] && { echo "ssh: connect to host down: timed out" >&2; exit 255; }
ASK_CACHE_DIR="$(dirname "$0")/peer-$alias" exec sh -c "$*"
''')
(T / "ssh").chmod(0o755)
sys.path.insert(0, str(MODULE / "bin"))
import doc_watch as dw  # noqa: E402
import helm_render  # noqa: E402

CLOCK = [1_800_000_000.0]


def row(space="sp-1", audience=("signedin",), state="ok", doc="docs/d.md"):
    return {"space": space, "url": "https://spacesheep.dev/@sam/" + space, "keys": ["crew@claude/x:" + doc],
            "repo": "crew", "doc": doc, "team": "t-crew", "state": state, "audience": list(audience), "why": ""}


def serve(*rows, error=None):
    (T / "rows.json").write_text(json.dumps({"error": error} if error else {"at": 0, "rows": list(rows)}))


def poll(peers=False):
    with patch.object(dw.time, "time", lambda: CLOCK[0]):
        return dw.poll(force=True, peers=peers)


def peer_cache(alias, pages, **kw):
    d = T / ("peer-" + alias)
    d.mkdir(exist_ok=True)
    (d / "doc-watch.json").write_text(json.dumps(dict({"pages": pages, "silence": {}, "hide": {}}, **kw)))


def cards():
    with patch.object(dw.time, "time", lambda: CLOCK[0]):
        return dw.cards()


def calls():
    try:
        return [json.loads(x) for x in (T / "calls.log").read_text().splitlines()]
    except FileNotFoundError:
        return []


class Watch(unittest.TestCase):
    def setUp(self):
        for f in ("cache/doc-watch.json", "calls.log"):
            (T / f).unlink(missing_ok=True)
        CLOCK[0] = 1_800_000_000.0

    def test_wide_page_is_one_guarded_card(self):
        serve(row(), row("sp-2", audience=()))
        poll()
        c = cards()
        self.assertEqual([x["key"] for x in c], ["doc-wide:sp-1"])
        self.assertTrue(c[0]["guarded"])
        self.assertEqual(c[0]["column"], helm_render.helmlib.columns()[0])
        self.assertIn("crew:docs/d.md — signedin", c[0]["title"])
        self.assertIn("since 2027-01-15", c[0]["rule"])
        self.assertIn("doc-watch silence sp-1", c[0]["rule"])
        # the shared board shows only its placeholder
        stripped = helm_render.strip_guarded([dict(c[0])])[0]
        self.assertEqual((stripped["title"], stripped.get("repo")), ("guarded — open it", "guarded"))
        self.assertNotIn("crew", json.dumps(stripped))

    def test_since_stays_while_the_audience_does(self):
        serve(row())
        poll()
        CLOCK[0] += 7200
        poll()
        self.assertEqual(dw.read()["pages"]["sp-1"]["since"], 1_800_000_000)
        serve(row(audience=("public",)))
        poll()
        self.assertEqual(dw.read()["pages"]["sp-1"]["since"], int(CLOCK[0]))

    def test_silence_a_span_then_it_returns(self):
        serve(row())
        poll()
        with patch.object(dw.time, "time", lambda: CLOCK[0]):
            self.assertIn("until", dw.silence("sp-1", "2h"))
        self.assertEqual(cards(), [])
        CLOCK[0] += 7201
        self.assertEqual([x["key"] for x in cards()], ["doc-wide:sp-1"])

    def test_silence_for_good_survives_restart_and_a_change_reraises(self):
        serve(row())
        poll()
        dw.silence("https://spacesheep.dev/@sam/sp-1")   # by its address
        importlib.reload(dw)   # a restart: the silence is the cache's, not the process's
        CLOCK[0] += 365 * 86400
        self.assertEqual(cards(), [])
        serve(row(audience=("public",)))
        poll()
        self.assertEqual([x["key"] for x in cards()], ["doc-wide:sp-1"])

    def test_hide_off_board_and_list_until_the_audience_changes(self):
        serve(row(), row("sp-2", doc="docs/e.md"))
        poll()
        dw.hide("crew:docs/e.md")   # by its doc
        self.assertEqual([x["key"] for x in cards()], ["doc-wide:sp-1"])
        rows, _ = dw.list_rows()
        self.assertEqual([r["space"] for r in rows], ["sp-1"])
        rows, _ = dw.list_rows(all_=True)
        self.assertEqual({r["space"]: r["quiet"] for r in rows}, {"sp-1": None, "sp-2": "hidden"})
        serve(row(), row("sp-2", doc="docs/e.md", audience=("signedin", "domain (lives in: crew: anyone at x.example)")))
        poll()
        self.assertEqual([x["key"] for x in cards()], ["doc-wide:sp-1", "doc-wide:sp-2"])
        dw.hide("sp-2")
        dw.unsilence("sp-2")
        self.assertEqual(len(cards()), 2)

    def test_a_page_back_in_its_team_or_gone_leaves(self):
        serve(row(), row("sp-2"))
        poll()
        dw.silence("sp-2")
        serve(row(audience=()), row("sp-2", state="gone"))
        poll()
        self.assertEqual(cards(), [])
        d = dw.read()
        self.assertEqual((sorted(d["pages"]), d["silence"]), (["sp-1"], {}))

    def test_unread_keeps_the_last_audience(self):
        serve(row())
        poll()
        serve(dict(row(), state="unread", audience=[], why="room down"))
        poll()
        c = cards()
        self.assertEqual(len(c), 1)
        self.assertIn("unread since: room down", c[0]["rule"])

    def test_reads_only_and_throttles(self):
        serve(row())
        poll()
        with patch.object(dw.time, "time", lambda: CLOCK[0] + 60):
            self.assertEqual(dw.poll(), [])   # inside the half hour: no read
        with patch.object(dw.time, "time", lambda: CLOCK[0] + 1801):
            dw.poll()
        self.assertEqual(calls(), [["sheep", "watch", "--json"]] * 2)

    def test_a_failing_read_waits_its_half_hour_too(self):
        serve(row())
        poll()
        serve(error="room down")
        for step in (1801, 300, 300):
            CLOCK[0] += step
            with patch.object(dw.time, "time", lambda: CLOCK[0]):
                dw.poll()
        self.assertEqual(len(calls()), 2)   # the first read, then one failed try: none in the half hour after it

    def test_a_peers_wide_page_is_a_card_here(self):
        serve()
        peer_cache("mini-a", {"sp-9": dict(row("sp-9"), since=1_799_000_000)})
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=mini-a,nap=down"}):
            notes = poll(peers=True)
            self.assertIn("doc watch: nap not read (exit 255)", notes)
            c = cards()
            self.assertEqual([x["key"] for x in c], ["doc-wide:sp-9"])
            self.assertIn("(pinned on mini)", c[0]["title"])
            self.assertTrue(c[0]["guarded"])
            dw.silence("sp-9")   # silenced here, where its card shows
            self.assertEqual(cards(), [])
            importlib.reload(dw)
            self.assertEqual(cards(), [])
            peer_cache("mini-a", {"sp-9": dict(row("sp-9", audience=("public",)), since=1_799_000_000)})
            poll(peers=True)
            self.assertEqual([x["key"] for x in cards()], ["doc-wide:sp-9"])   # a new audience: alerted again
            # a peer that does not answer keeps its pages as last read
            with patch.dict(os.environ, {"STALLS_PEERS": "mini=down"}):
                poll(peers=True)
            self.assertEqual([x["key"] for x in cards()], ["doc-wide:sp-9"])
            # the peer's own silence holds here too, and a page the peer no longer has leaves with this cache's silence
            peer_cache("mini-a", {"sp-9": dict(row("sp-9", audience=("public",)))},
                       silence={"sp-9": {"audience": ["public"], "until": None}})
            poll(peers=True)
            self.assertEqual(cards(), [])
            dw.silence("sp-9")
            peer_cache("mini-a", {})
            poll(peers=True)
            self.assertEqual((cards(), dw.read()["silence"]), ([], {}))
        # a peer list that names none (or did not read: stalls.peers says [] for both) keeps the rows and their silences
        # a week, then they go
        peer_cache("mini-a", {"sp-9": dict(row("sp-9"))})
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=mini-a"}):
            poll(peers=True)
            dw.silence("sp-9")
        with patch.dict(os.environ, {"STALLS_PEERS": ""}):
            poll(peers=True)
            self.assertEqual((sorted(dw.read()["peers"]), sorted(dw.read()["silence"])), (["mini", "nap"], ["sp-9"]))
            CLOCK[0] += dw.UNLISTED_KEEP_S + 1
            poll(peers=True)
        self.assertEqual((dw.read().get("peers"), dw.read()["silence"]), ({}, {}))

    def test_off_the_board_host_no_peer_rows_stay(self):
        serve()
        peer_cache("mini-a", {"sp-9": dict(row("sp-9"))})
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=mini-a"}):
            poll(peers=True)
            self.assertEqual(len(cards()), 1)
            poll(peers=False)   # a host that is not the board host's own poll
        self.assertEqual((cards(), dw.read()["peers"]), ([], {}))
        args = argparse.Namespace(verb="poll", page=None, span=None, all=False, json=False)
        with patch.object(dw, "board_host", lambda: False), patch.dict(os.environ, {"STALLS_PEERS": "mini=mini-a"}), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(dw.command(args), 0)
        self.assertEqual(dw.read()["peers"], {})

    def test_reads_that_fail_or_stop_are_cards_after_a_day(self):
        serve(dict(row(), state="unread", audience=[], why="a key off the Team"))
        poll()
        self.assertEqual(cards(), [])
        rows, _ = dw.list_rows()
        self.assertEqual(rows[0]["state"], "unread")
        CLOCK[0] += dw.FAULT_CARD_AFTER + 60
        poll()
        c = cards()
        self.assertEqual([(x["key"], x.get("guarded")) for x in c], [("doc-wide:sp-1", True)])
        self.assertIn("audience unread for over a day", c[0]["title"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dw.command(argparse.Namespace(verb=None, page=None, span=None, all=False, json=False))
        self.assertIn("audience unknown", out.getvalue())
        # a peer the board host cannot read, and a peer whose own poll stopped
        serve()
        CLOCK[0] = 1_800_000_000.0
        peer_cache("mini-a", {}, read_at=1_800_000_000)
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=mini-a"}):
            poll(peers=True)
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=down"}):
            poll(peers=True)
            CLOCK[0] += dw.FAULT_CARD_AFTER + 60
            poll(peers=True)
        c = [x for x in cards() if x["key"].startswith("doc-wide:unread")]
        self.assertEqual([x["key"] for x in c], ["doc-wide:unread:mini"])
        self.assertIn("could not read it", c[0]["rule"])
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=mini-a"}):
            poll(peers=True)
        c = [x for x in cards() if x["key"].startswith("doc-wide:unread")]
        self.assertIn("its own read stopped", c[0]["rule"])

    def test_a_host_that_cannot_tell_keeps_the_peers_rows_and_silences(self):
        serve()
        peer_cache("mini-a", {"sp-9": dict(row("sp-9"))})
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=mini-a"}):
            poll(peers=True)
            dw.silence("sp-9")   # for good
            poll(peers=None)     # scutil timed out: board_host could not tell
            self.assertEqual((sorted(dw.read()["peers"]), sorted(dw.read()["silence"])), (["mini"], ["sp-9"]))
            poll(peers=True)
            self.assertEqual(cards(), [])   # the owner's silence held over the poll that could not tell
        import surfaces
        for here, want in (("unknown", None), ("", None), ("testhost", False), ("cloud", False)):
            with patch.object(surfaces, "host", lambda here=here: here), \
                    patch.object(dw.helmlib, "_common", lambda: argparse.Namespace(LAPTOP="laptop", CONFIG=T / "config", config_read=lambda _: (None, None))):
                self.assertIs(dw.board_host(), want, here)
        with patch.object(surfaces, "host", lambda: "laptop"), \
                patch.object(dw.helmlib, "_common", lambda: argparse.Namespace(LAPTOP="laptop")):
            self.assertIs(dw.board_host(), True)
        with patch.object(dw.helmlib, "_common", lambda: (_ for _ in ()).throw(RuntimeError("no overlay"))):
            self.assertIsNone(dw.board_host())

    def test_the_unread_card_silences_and_hides_until_it_reads(self):
        serve(row(audience=()))
        poll()
        serve(dict(row(audience=()), state="unread", why="team deleted"))
        poll()
        CLOCK[0] += dw.FAULT_CARD_AFTER + 60
        poll()
        self.assertEqual([x["key"] for x in cards()], ["doc-wide:sp-1"])
        self.assertIn("doc-watch silence sp-1", cards()[0]["rule"])
        with patch.object(dw.time, "time", lambda: CLOCK[0]):
            said = dw.silence("sp-1")
        self.assertIn("silenced for good while it reads audience unknown", said)
        self.assertEqual(cards(), [])
        rows, _ = dw.list_rows()
        self.assertEqual(rows[0]["quiet"], "silenced")
        dw.unsilence("sp-1")
        with patch.object(dw.time, "time", lambda: CLOCK[0]):
            said = dw.hide("sp-1")
        self.assertIn("hidden while it reads audience unknown", said)
        self.assertEqual((cards(), dw.list_rows()[0]), ([], []))
        # the first read that answers lifts the word given for the unknown audience; a wide answer is alerted
        serve(row())
        poll()
        self.assertEqual((dw.read()["hide"], [x["key"] for x in cards()]), ({}, ["doc-wide:sp-1"]))

    def test_a_stale_peer_row_never_shadows_a_live_one(self):
        serve()
        peer_cache("mini-a", {"sp-9": dict(row("sp-9", audience=()))})
        peer_cache("zed-a", {"sp-9": dict(row("sp-9"))})
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=mini-a,zed=zed-a"}):
            poll(peers=True)
        with patch.dict(os.environ, {"STALLS_PEERS": "zed=zed-a"}):
            CLOCK[0] += 3600
            poll(peers=True)   # mini is no longer listed: its row stays a week, but zed's fresh read wins
        self.assertEqual([(x["key"], "(pinned on zed)" in x["title"]) for x in cards()], [("doc-wide:sp-9", True)])
        peer_cache("zed-a", {"sp-9": dict(row("sp-9", audience=()))})
        peer_cache("mini-a", {"sp-9": dict(row("sp-9"))})
        with patch.dict(os.environ, {"STALLS_PEERS": "zed=zed-a"}):
            poll(peers=True)
        self.assertEqual(cards(), [])   # nor the reverse: a stale wide row raises nothing over zed's narrow one

    def test_a_peers_own_read_is_judged_as_of_the_last_good_read(self):
        serve()
        peer_cache("mini-a", {}, read_at=1_800_000_000)
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=mini-a"}):
            poll(peers=True)
        CLOCK[0] += 2 * 86400   # the board host slept; the first ssh read on waking fails
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=down"}):
            poll(peers=True)
        self.assertEqual([x["key"] for x in cards()], [])
        # a peer the list stopped naming is judged no further: no fault for its unlisted week
        with patch.dict(os.environ, {"STALLS_PEERS": ""}):
            for _ in range(3):
                CLOCK[0] += 86400
                poll(peers=True)
                self.assertEqual([x for x in cards() if "own read stopped" in x.get("rule", "")], [])

    def test_a_peer_stamp_that_is_no_number_breaks_no_card(self):
        serve(row())
        peer_cache("mini-a", {"sp-9": dict(row("sp-9"))}, read_at="2026-12-08T10:00", error_since="soon")
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=mini-a"}):
            poll(peers=True)
        self.assertEqual(sorted(x["key"] for x in cards()), ["doc-wide:sp-1", "doc-wide:sp-9"])
        self.assertEqual(dw._when("not a time"), "?")

    def test_a_silence_or_hide_is_spent_by_another_audience(self):
        for verb in (dw.silence, dw.hide):
            (T / "cache/doc-watch.json").unlink(missing_ok=True)
            serve(row())
            poll()
            verb("sp-1")
            self.assertEqual(cards(), [])
            serve(row(audience=()))   # narrowed back to the Team
            poll()
            self.assertEqual((dw.read()["silence"], dw.read()["hide"]), ({}, {}))
            serve(row())              # opened as signed in again: a new widening, alerted
            poll()
            self.assertEqual([x["key"] for x in cards()], ["doc-wide:sp-1"], verb.__name__)
        # an unread page keeps its silence: its audience is still the last one read
        dw.silence("sp-1")
        serve(dict(row(audience=()), state="unread", why="room down"))
        poll()
        self.assertEqual(sorted(dw.read()["silence"]), ["sp-1"])
        self.assertEqual(cards(), [])

    def test_a_peers_unknown_audience_silence_lapses_once_it_reads(self):
        serve()
        CLOCK[0] -= dw.FAULT_CARD_AFTER + 60
        peer_cache("mini-a", {"sp-9": dict(row("sp-9", audience=()), state="unread", unread_since=CLOCK[0])})
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=mini-a"}):
            CLOCK[0] += dw.FAULT_CARD_AFTER + 60
            poll(peers=True)
            self.assertEqual([x["key"] for x in cards()], ["doc-wide:sp-9"])
            dw.silence("sp-9")
            self.assertEqual(cards(), [])
            peer_cache("mini-a", {"sp-9": dict(row("sp-9", audience=()))})
            poll(peers=True)
            self.assertEqual(dw.read()["silence"], {})   # spent by the read
            peer_cache("mini-a", {"sp-9": dict(row("sp-9", audience=()), state="unread", unread_since=CLOCK[0])})
            CLOCK[0] += dw.FAULT_CARD_AFTER + 60
            poll(peers=True)
            self.assertEqual([x["key"] for x in cards()], ["doc-wide:sp-9"])   # the next outage is a card again

    def test_a_stamp_that_is_no_number_never_stops_the_poll(self):
        serve(row())
        p = T / "cache/doc-watch.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"pages": {}, "read_at": "2026-12-10", "tried_at": "soon"}))
        with patch.object(dw.time, "time", lambda: CLOCK[0]):
            self.assertEqual(dw.poll(), [])
        self.assertEqual([x["key"] for x in cards()], ["doc-wide:sp-1"])

    def test_an_unlisted_peer_raises_no_fault(self):
        serve()
        peer_cache("mini-a", {}, read_at=1_800_000_000)
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=mini-a"}):
            poll(peers=True)
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=down"}):
            CLOCK[0] += 3600
            poll(peers=True)   # an ssh error, two hours old by the next poll
        with patch.dict(os.environ, {"STALLS_PEERS": ""}):
            for _ in range(3):
                CLOCK[0] += 86400
                poll(peers=True)
                self.assertEqual([x["key"] for x in cards()], [])

    def test_a_peers_own_silence_is_named_by_unsilence(self):
        serve()
        peer_cache("mini-a", {"sp-9": dict(row("sp-9"))}, silence={"sp-9": {"audience": ["signedin"], "until": None}})
        with patch.dict(os.environ, {"STALLS_PEERS": "mini=mini-a"}):
            poll(peers=True)
        self.assertEqual(cards(), [])
        self.assertIn("still silenced by mini's own word", dw.unsilence("sp-9"))
        rows, _ = dw.list_rows()
        self.assertEqual((rows[0]["quiet"], rows[0]["quiet_on"], rows[0]["until"]), ("silenced", "mini", None))

    def test_a_malformed_peers_row_is_a_torn_cache(self):
        p = T / "cache/doc-watch.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"pages": {}, "peers": {"lap": []}}))
        self.assertEqual([x["key"] for x in cards()], ["doc-wide:cache"])
        args = argparse.Namespace(verb="poll", page=None, span=None, all=False, json=False)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(dw.command(args), 2)   # the verb says the read failed

    def test_the_watch_only_reads(self):
        src = (MODULE / "bin/doc_watch.py").read_text()
        for word in ("delete_space", "share_space", "\"deploy\"", "\"share\"", "\"delete\""):
            self.assertNotIn(word, src)

    def test_a_failing_read_cards_after_a_day(self):
        serve(error="no spacesheep key on this host")
        self.assertIn("no spacesheep key", poll()[0])
        self.assertEqual(cards(), [])
        CLOCK[0] += 27 * 3600
        poll()
        self.assertEqual([(x["key"], x.get("guarded")) for x in cards()], [("doc-wide:unread", None)])

    def test_torn_cache_is_a_card_and_no_verb_writes_over_it(self):
        p = T / "cache/doc-watch.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{torn")
        self.assertEqual([x["key"] for x in cards()], ["doc-wide:cache"])
        with self.assertRaises(ValueError):
            dw.silence("sp-1")
        self.assertEqual(p.read_text(), "{torn")

    def test_spans_and_names(self):
        self.assertEqual([dw.span_seconds(s) for s in ("90m", "2h", "3d", "1w", "forever", None)],
                         [5400, 7200, 259200, 604800, None, None])
        for bad in ("0h", "2y", "soon"):
            with self.assertRaises(ValueError):
                dw.span_seconds(bad)
        serve(row(), row("sp-2", doc="docs/d.md"))
        poll()
        with self.assertRaises(ValueError) as e:
            dw.silence("docs/d.md")
        self.assertIn("names 2 pages", str(e.exception))

    def test_the_verbs_through_helm(self):
        serve(row())
        poll()
        env = dict(os.environ, PATH="/usr/bin:/bin")
        helm = [sys.executable, str(MODULE / "libexec/helm"), "doc-watch"]
        r = subprocess.run(helm + ["silence", "sp-1", "--for", "3d"], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("silenced until", r.stdout)
        r = subprocess.run(helm + ["list", "--json"], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(json.loads(r.stdout)["rows"][0]["quiet"], "silenced")
        r = subprocess.run(helm + ["hide", "sp-1", "--for", "2h"], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 2)
        r = subprocess.run(helm, capture_output=True, text=True, env=env, timeout=60)
        self.assertIn("silenced until", r.stdout)


if __name__ == "__main__":
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        res = unittest.main(exit=False, verbosity=1, argv=[sys.argv[0]]).result
    sys.stderr.write(buf.getvalue())
    print("doc watch: %d run, %d failed" % (res.testsRun, len(res.failures) + len(res.errors)))
    SANDBOX.cleanup()
    sys.exit(0 if res.wasSuccessful() else 1)
