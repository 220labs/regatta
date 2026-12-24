#!/usr/bin/env bash
# Vendor run records on local and ssh readers. Scratch HOME and repo only;
# the adapter raises if a vendor record tries to read a Claude transcript.
set -eu
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export HOME="$T/home" REGATTA_CONFIG="$T/config" PYTHONPYCACHEPREFIX="$T/pycache"
export REGATTA_HOME="$(cd "$B/../../.." && pwd)"
for v in $(env | sed -nE 's/^((CLAUDE|DISPATCH|PLAN|STALLS|HELM|SKIPPER)_[A-Za-z0-9_]*)=.*/\1/p'); do unset "$v"; done
unset REGATTA_UNATTENDED WEEKLY_RUN CLAUDECODE
mkdir -p "$HOME"
. "$(dirname "$0")/config_fixture.sh"; fixture_config "$REGATTA_CONFIG" || exit 1
printf '[user]\nname = test\nemail = test@example.invalid\n[init]\ndefaultBranch = main\n' > "$T/gitconfig"
export GIT_CONFIG_GLOBAL="$T/gitconfig"
QR="$T/repo"; QB=claude/test/vendor
git init -q -b main "$QR"
git -C "$QR" commit -q --allow-empty -m init
git -C "$QR" checkout -qb "$QB"
echo "vendor records: live between turns, record ends and replies on peers"
cat > "$T/vendor-records.py" <<'PY'
import json, os, subprocess, sys
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,sys.argv[1])
import stalls
st={"mode":"vendor","agent":"antigravity","session":"vendor-run","pid":os.getpid(),"turn_pid":None,
    "repo":sys.argv[2],"wt":sys.argv[2],"branch":sys.argv[3],"topic":"vendor-build","started":1,
    "last_answer":"This text is still between turns."}
def no_transcript(*a,**kw): raise AssertionError("a vendor has no Claude transcript")
ad=SimpleNamespace(status=no_transcript,list=lambda:[],last_reply=no_transcript)
def view(alive,watcher=False):
    d=stalls.facts([("vendor.json",st)],ad,lambda s:alive,lambda s:not watcher,())
    d["raw"]={"vendor.json":dict(st)}
    return d
def judge(d,queued=None,queued_out=None):
    return stalls.judge_runs("buildbox-agy",d,[("buildbox-agy","vendor.json",dict(st))],set(),set(),100,
                             queued=queued,queued_out=queued_out)
assert judge(view(True)) == ([],[])  # turn_pid=None never means gone
st.update(ended=50,end_reason="never started: its claim moved (S14)")
assert judge(view(False)) == ([],[])  # a lost claim ran no vendor and owes no S1 stall
st.pop("ended"); st.pop("end_reason")
st.update(ended=50,outcome="clean",end_reason="review and check clean",last_answer="A vendor answer without a closing line.")
s,u=judge(view(False))
assert len(s)==1 and s[0]["class"]=="S6" and s[0]["action"]=="raise" and not u
assert s[0]["rule"]=="done, no hand-over: it waits for /finish",s[0]
st["watcher"]=os.getpid()   # dispatch's shell still runs the hand-over: no launch yet is no stall
assert judge(view(False,watcher=True)) == ([],[])
st["ended"]=100-stalls.HANDOVER_GRACE-1   # the same live shell, past the grace: a hung hand-over raises
s,u=judge(view(False,watcher=True)); assert len(s)==1 and s[0]["class"]=="S6",s
st["ended"]=50
s,u=judge(view(False))   # the same recorded watcher, gone: no live hand-over, so it raises
assert len(s)==1 and s[0]["class"]=="S6" and s[0]["rule"]=="done, no hand-over: it waits for /finish",s[0]
st.pop("watcher")
handover_line=stalls.helmlib._common().HANDOVER_LINE
st.update(outcome="clean",launch="declined: its brief names open steps: docs/plan.md S2 — build it",
          last_answer=handover_line)
s,u=judge(view(False))
assert len(s)==1 and s[0]["class"]=="S6" and s[0]["action"]=="raise" and not u
assert s[0]["rule"]=="closing line: hand-over, its launch never started",s[0]
assert any("declined: its brief names open steps" in line for line in s[0]["evidence"]),s[0]
st.update(outcome="clean",launch="no launch — no hand-over: the mode is ask, the owner lands it; to land: run /finish on this branch",
          last_answer=handover_line)
s,u=judge(view(False))
assert len(s)==1 and s[0]["rule"]=="done, no hand-over: it waits for /finish",s[0]
st.update(outcome="clean",ending="requeued by dispatch --requeue",end_reason="requeued by dispatch --requeue",
          launch="no launch — it was requeued (dispatch --requeue): the session that continues it lands it; to land: let the queued or scheduled build finish, then hand over its result",
          last_answer="Done.")
s,u=judge(view(False),queued=lambda r,b,**kw:False)
assert len(s)==1 and s[0]["rule"]=="done, no hand-over: it waits for /finish",s[0]
assert any("it was requeued (dispatch --requeue)" in line for line in s[0]["evidence"]),s[0]
st.pop("ending",None)
st.update(outcome="clean",launch="",next_scheduled=True)
assert judge(view(False)) == ([],[])
st.pop("next_scheduled",None)
# wharf-runs' no-commit-lands: a no-commit hold on a branch with its own build goes to its landing: queued, or being
# judged by the live watcher, it is no stall; declined, unjudged with the watcher gone, or with no build, it raises
nc=dict(outcome="held",hold_code="no-commit",no_commit_built=True,exit=1,ended=50,
        end_reason='the builder committed nothing; answer: "done"')
st.update(nc,launch="queued: settled finish with its build end"); assert judge(view(False)) == ([],[])
st.update(launch="",watcher=os.getpid()); assert judge(view(False,watcher=True)) == ([],[])
st["ended"]=100-stalls.HANDOVER_GRACE-1; assert judge(view(False,watcher=True))[0][0]["class"]=="S1"
st["ended"]=50; assert judge(view(False))[0][0]["class"]=="S1"
st.pop("watcher")
st.update(launch="no launch — uncommitted changes"); assert judge(view(False))[0][0]["class"]=="S1"
# an outboxed landing refused at its replay: the sweep's park writes dispatch-queue's NO_COMMIT_PARKED over "queued"
st.update(launch="no launch — its landing was refused at its replay"); assert judge(view(False))[0][0]["class"]=="S1"
st.update(no_commit_built=False,launch="queued: finish"); assert judge(view(False))[0][0]["class"]=="S1"
st.pop("no_commit_built"); st.pop("hold_code"); st["launch"]=""
# redo-remedy-flip: a hold or failed end a remedy may take, its queue's word not in yet: the live watcher is sending it
for outcome, code in (("held","merge"),("failed","sandbox")):
    st.update(outcome=outcome,hold_code=code,exit=1,ended=50,end_reason="held: x",watcher=os.getpid())
    assert judge(view(False,watcher=True)) == ([],[]),(outcome,code)
    assert judge(view(False))[0][0]["class"]=="S1"   # the watcher gone
    for late in ({"ended":100-stalls.HANDOVER_GRACE-1},{"vendor_next":"parked for a person (merge)"},{"remedy":"merge"},
                 {"hold_code":"ask"}):
        kept=dict(st); st.update(late)
        assert judge(view(False,watcher=True))[0][0]["class"]=="S1",late
        st.clear(); st.update(kept)
st.pop("watcher"); st.pop("hold_code")
st.update(outcome="fallback",exit=3,end_reason="vendor pre-flight fallback")
assert judge(view(False)) == ([],[])
for patch_fields in ({"outcome":"held","exit":4,"end_reason":"vendor start refused","retry_claude":False},
                     {"outcome":"failed","exit":4,"end_reason":"refused for now: before any vendor turn: fetch","retry_claude":False},
                     {"outcome":"failed","exit":1,"end_reason":"the builder committed nothing","retry_claude":True},
                     {"outcome":"failed","exit":1,"end_reason":"agy turn timed out","retry_claude":False,"retry_vendor":True},
                     # account-drain S5: a usage limit after a turn, exit 1 and no retry flag, put back by the queue
                     {"outcome":"limit","exit":1,"end_reason":"usage limit: You've hit your usage limit","retry_claude":False},
                     # vendor-pending-retry: a CI pending wait requeued by the queue, exit 1 and no retry flag
                     {"outcome":"pending","exit":1,"end_reason":"PENDING CI — no CI verdict within --ci-wait","retry_claude":False,
                      "vendor_next":"re-queued to check CI again in 30 min (1/2), its work kept"},
                     # redo-remedy-flip: the remedy run that did its work, and the hold or failed end whose remedy is queued
                     # (a failed end keeps its retry flag; an end held in the outbox wraps the queue's words)
                     {"outcome":"remedied","exit":0,"end_reason":"","retry_claude":False},
                     {"outcome":"held","exit":1,"end_reason":"held: origin/main does not merge","retry_claude":False,
                      "vendor_next":"a Claude remedy run of this merge hold is queued, then its arm goes on"},
                     {"outcome":"failed","exit":1,"end_reason":"the builder committed nothing","retry_claude":False,
                      "retry_vendor":True,
                      "vendor_next":"a Claude remedy run of this sandbox hold is queued, then its arm goes on"},
                     {"outcome":"held","exit":1,"end_reason":"held: origin/main does not merge","retry_claude":False,
                      "vendor_next":"queue home did not answer: this end waits in this host's outbox and replays when it does "
                                    "(a Claude remedy run of this merge hold is queued, then its arm goes on)"}):
    st.update({"retry_vendor":False, "vendor_next":"", **patch_fields})
    qout=[]
    qchecks=[]
    def pending(r,b,**kw):
        qchecks.append((r,b))
        return True
    assert judge(view(False),queued=pending,queued_out=qout) == ([],[])
    assert qchecks==[(os.path.basename(st["repo"]),st["branch"])],qchecks
    assert len(qout)==1 and qout[0]["branch"]==st["branch"]
    if (st.get("retry_claude") or st.get("retry_vendor")) and not st["vendor_next"]:
        assert qout[0]["why"]=="retry queued",qout
    elif st.get("outcome")=="limit":
        assert qout[0]["why"]=="limit: queued again",qout
    elif st.get("outcome")=="pending":
        assert qout[0]["why"]=="pending: queued again",qout
    elif st["outcome"]=="remedied" or st["vendor_next"]:
        assert qout[0]["why"]=="remedy: queued again",qout
        parked=lambda r,b,**kw:True
        parked.last_parked=True   # its entry parked for a person since: a card, as a pending end's is
        s,u=judge(view(False),queued=parked)
        assert len(s)==1 and s[0]["class"]=="S1",s
    s,u=judge(view(False),queued=lambda r,b,**kw:False)
    assert len(s)==1 and s[0]["class"]=="S1" and s[0]["action"]=="raise" and not u
st.update(outcome="pending",exit=1,retry_claude=False,retry_vendor=False,
          end_reason="PENDING CI — no CI verdict within --ci-wait",
          vendor_next="parked for a person (vendor-ci-pending): `dispatch <branch> --person` queues it again")
s,u=judge(view(False),queued=lambda r,b,**kw:True)
assert len(s)==1 and s[0]["class"]=="S1" and s[0]["action"]=="raise" and not u
# Offline-outbox 3rd pending end, _sweep-settled 3rd pending end (no vendor_next), and an earlier requeued pending
# entry later parked (e.g. branch-gone) all raise S1 even though Holds.why returns truthy for parked ledger jobs.
class _StubHolds:
    why_text = ""
    def why(self, r, b, here=None):
        return self.why_text
    def read(self):
        return ({}, [], None)
sholds = _StubHolds()
with patch.object(stalls, "queue_reader", return_value=sholds):
    qr = stalls.QueueRead()
    for vnext, qwhy in (
        ("queue home did not answer: this end waits in this host's outbox and replays when it does "
         "(parked for a person (vendor-ci-pending): `dispatch <branch> --person` queues it again)",
         "its job is parked in dispatch's queue (fleet:repo--t: its vendor build ended pending after 2 CI waits)"),
        (None,
         "its job is parked in dispatch's queue (fleet:repo--t: its vendor build ended pending after 2 CI waits)"),
        ("re-queued to check CI again in 30 min (1/2), its work kept",
         "its job is parked in dispatch's queue (fleet:repo--t: its branch left origin)"),
    ):
        st.pop("vendor_next", None)
        if vnext is not None:
            st["vendor_next"] = vnext
        sholds.why_text = qwhy
        qout = []
        s, u = judge(view(False), queued=qr, queued_out=qout)
        assert len(s) == 1 and s[0]["class"] == "S1" and s[0]["action"] == "raise" and not u and not qout, (vnext, qwhy, s, qout)
    # A subsequent genuinely queued pending wait on the same QueueRead resets last_parked and records queued_out.
    st["vendor_next"] = "re-queued to check CI again in 30 min (1/2), its work kept"
    sholds.why_text = "its next step waits in dispatch's queue (fleet:repo--t queued)"
    qout = []
    assert judge(view(False), queued=qr, queued_out=qout) == ([], [])
    assert len(qout) == 1 and qout[0]["why"] == "pending: queued again", qout
    # park-prevention S2 (R8): a third pending end parked on its sweep's `ci` wake is queued, no S1 at its park
    # (queue_holds words it apart from a person's park); the queue cards it once the wake stays unproved past 48 hours
    st.update(vendor_next="parked on its wake `ci` (ci): the sweep queues it again once its CI answers")
    sholds.why_text = "its job waits on its wake `ci` in dispatch's queue (fleet:repo--t: its sweep proves it)"
    qout = []
    assert judge(view(False), queued=qr, queued_out=qout) == ([], []) and not qr.last_parked
    assert len(qout) == 1 and qout[0]["why"] == "pending: queued again", qout
    # redo-remedy-flip: a held end its host's sweep settled (its dispatch died first) carries no words of the queue's;
    # the entry's own history names the run its remedy was put on, and no other run's hold is taken for it
    held_st = dict(st)
    st.pop("vendor_next")
    st.update(outcome="held", exit=1, end_reason="held: origin/main does not merge")
    # (the outcome's default words are what an end word that met an unread store leaves); a queue that does not read
    # holds the branch, as it holds every branch
    waits, own = "its next step waits in dispatch's queue (fleet:repo--t queued)", st["session"]
    default = "resolve the hold and dispatch again"
    for held, held_why, words, said in ((own, waits, None, "remedy: queued again"), ("another-run", waits, None, None),
                                        (own, waits, default, "remedy: queued again"), ("another-run", waits, default, None),
                                        (own, "its job is parked in dispatch's queue (fleet:repo--t: x)", None, None),
                                        # an offline home answers with its last fetch, the remedy's row not in it yet
                                        ("another-run", "unreachable: a queued step counts as there", None, "unreadable queue"),
                                        (None, "unreachable: a queued step counts as there", None, "unreadable queue"),
                                        # an end this host's outbox holds settled, its words naming no remedy, cards
                                        (None, "unreachable: a queued step counts as there",
                                         "queue home did not answer: this end waits (%s)" % default, None),
                                        ("another-run", "unreachable: a queued step counts as there",
                                         "queue home did not answer: this end waits (parked: x)", None)):
        sholds.why_text = held_why
        st.pop("vendor_next", None)
        if words:
            st["vendor_next"] = words
        entries = None if held is None else [{"remedies": [{"code": "merge", "held": held}]}]
        with patch.object(sholds, "read", return_value=(entries, [], None), create=True):
            qout = []
            s, u = judge(view(False), queued=qr, queued_out=qout)
        assert [x["why"] for x in qout] == ([said] if said else []), (held, held_why, words, qout)
        assert [x["class"] for x in s] == ([] if said else ["S1"]) and not u, (held, held_why, words, s)
        assert [x.get("remedy") for x in qout] == ([True if said == "remedy: queued again" else None] if said else []), qout
    # a hold no remedy can take (an ask), or a remedy's own, asks the queue nothing: its card stands through an outage
    sholds.why_text = "unreachable: a queued step counts as there"
    st.pop("vendor_next", None)
    for fields in ({"hold_code": "ask"}, {"hold_code": "merge", "remedy": "merge"}):
        st.update(fields)
        with patch.object(sholds, "read", return_value=(None, [], None), create=True):
            qout = []
            s, u = judge(view(False), queued=qr, queued_out=qout)
        assert [x["class"] for x in s] == ["S1"] and not u and not qout, (fields, s, qout)
    st.clear()
    st.update(held_st)
# A skippered/ship-tracked vendor build requeued on CheckPending (whose build-review.json ended `held` and whose
# VENDOR_PENDING_WAIT == HANDOVER_GRACE) emits no run_ends row while in queued_runs (`held`), and digests once parked.
import digestlib
br_dir = os.path.join(sys.argv[2], ".git", "claude")
os.makedirs(br_dir, exist_ok=True)
with open(os.path.join(br_dir, "build-review.json"), "w") as f:
    json.dump({"session": "vendor-run", "rounds": [{"check": None}], "ended": 50, "outcome": "held"}, f)
st.update(manager="sk-1", outcome="pending", exit=1, ended=50,
          end_reason="PENDING CI — no CI verdict within --ci-wait",
          vendor_next="re-queued to check CI again in 30 min (1/2), its work kept")
vw_pend = view(False)
qout_pend = []
s_pend, u_pend = stalls.judge_runs("buildbox-agy", vw_pend, [("buildbox-agy", "vendor.json", dict(st))],
                                   set(), set(), 50 + 1805, queued=lambda r, b, **kw: True, queued_out=qout_pend)
assert (s_pend, u_pend) == ([], []) and len(qout_pend) == 1, (s_pend, u_pend, qout_pend)
assert stalls.run_ends({"buildbox-agy": vw_pend}, s_pend, u_pend, set(), qout_pend, 50 + 1805) == []
# redo-remedy-flip: nor does a hold whose Claude remedy is queued, its review loop ended `held` alike
pend_st = dict(st)
st.update(outcome="held", end_reason="held: origin/main does not merge",
          vendor_next="a Claude remedy run of this merge hold is queued, then its arm goes on")
vw_rem = view(False)
for last_parked, rows in ((False, 0), (True, 1)):
    held_q = lambda r, b, **kw: True
    held_q.last_parked = last_parked
    qout_rem = []
    s_rem, u_rem = stalls.judge_runs("buildbox-agy", vw_rem, [("buildbox-agy", "vendor.json", dict(st))],
                                     set(), set(), 50 + 1805, queued=held_q, queued_out=qout_rem)
    ends_rem = stalls.run_ends({"buildbox-agy": vw_rem}, s_rem, u_rem, set(), qout_rem, 50 + 1805)
    assert (len(s_rem), len(ends_rem), len(qout_rem)) == (rows, rows, 1 - rows), (last_parked, s_rem, ends_rem, qout_rem)
    assert all(digestlib.owed(x)[1:3] == ("owner", True) for x in ends_rem), ends_rem
# (while the queue home does not read, the hold's own words still prove its remedy; an unread queue alone proves none)
for words, rows in ((st["vendor_next"], 0), (None, 1)):
    st.pop("vendor_next", None)
    if words:
        st["vendor_next"] = words
    vw_rem, unread_q, qout_rem = view(False), stalls.QueueRead(), []
    with patch.object(stalls, "queue_reader", return_value=sholds), \
            patch.object(sholds, "why_text", "unreachable: a queued step counts as there"), \
            patch.object(sholds, "read", return_value=([], [], None), create=True):
        s_rem, u_rem = stalls.judge_runs("buildbox-agy", vw_rem, [("buildbox-agy", "vendor.json", dict(st))],
                                         set(), set(), 50 + 1805, queued=unread_q, queued_out=qout_rem)
    ends_rem = stalls.run_ends({"buildbox-agy": vw_rem}, s_rem, u_rem, set(), qout_rem, 50 + 1805)
    assert (s_rem, u_rem, [x["why"] for x in qout_rem]) == ([], [], ["unreadable queue"]), (words, s_rem, qout_rem)
    assert len(ends_rem) == rows, (words, ends_rem)
st.clear()
st.update(pend_st)
st["vendor_next"] = "parked for a person (vendor-ci-pending): `dispatch <branch> --person` queues it again"
vw_park = view(False)
qout_park = []
s_park, u_park = stalls.judge_runs("buildbox-agy", vw_park, [("buildbox-agy", "vendor.json", dict(st))],
                                   set(), set(), 50 + 1805, queued=lambda r, b, **kw: True, queued_out=qout_park)
ends_park = stalls.run_ends({"buildbox-agy": vw_park}, s_park, u_park, set(), qout_park, 50 + 1805)
assert len(s_park) == 1 and s_park[0]["class"] == "S1" and not qout_park and len(ends_park) == 1, (s_park, qout_park, ends_park)
assert digestlib.owed(ends_park[0])[1:3] == ("owner", True), digestlib.owed(ends_park[0])
st.pop("manager", None)
os.unlink(os.path.join(br_dir, "build-review.json"))
st.pop("vendor_next",None)
st.update(outcome="failed",exit=1,retry_claude=False,retry_vendor=False,end_reason="vendor process failed")
s,u=judge(view(False)); assert len(s)==1 and s[0]["action"]=="raise" and not u
# pipeline S2: the machine end's own stalls are S1 cards; a blocked result relayed to a skipper is its ask, no card
for outcome in ("red","no result"):
    st.update(outcome=outcome,exit=1,end_reason=outcome)
    s,u=judge(view(False),queued=lambda r,b,**kw:False)
    assert len(s)==1 and s[0]["class"]=="S1" and s[0]["rule"]=="vendor build "+outcome,s
st.update(outcome="held",exit=1,end_reason="builder blocked: D1",relay={"item":"D1","doc":"docs/x.md","relayed":True})
assert judge(view(False),queued=lambda r,b,**kw:False) == ([],[])
st["relay"]["relayed"]=False
s,u=judge(view(False),queued=lambda r,b,**kw:False); assert len(s)==1 and s[0]["class"]=="S1",s
st.pop("relay")
st.update(outcome="clean",launch="queued: finish")
assert judge(view(False)) == ([],[])
# The peer probe embeds facts(), so it must work without the local imports too.
rc=stalls._load_bin("dispatch-rc")
source=stalls.probe_source(rc)
assert '"last_answer" in st' in source
peer=os.path.join(os.environ["HOME"],"Library/Logs/claude-weekly/run-seed-runs")
os.makedirs(peer,exist_ok=True)
with open(os.path.join(peer,"vendor.json"),"w") as f: json.dump(st,f)
import datetime
with open(os.path.join(os.path.dirname(peer),"builder-rotation.jsonl"),"w") as f:
    f.write(json.dumps({"ts":datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        "arm":"gpt-big","coin":3,"never_started":True})+"\n")
r=subprocess.run([sys.executable,"-c",source,"[]"],capture_output=True,text=True)
assert r.returncode==0,r.stderr
assert json.loads(r.stdout)["records"]["vendor.json"]["status"]["last_message"]==st["last_answer"]
assert "gpt-big" in json.loads(r.stdout)["builder"]["draws"]
assert "gpt-big" not in json.loads(r.stdout)["builder"]["turns"]
with patch.dict(os.environ,STALLS_PEERS=""):
    assert stalls.peers()=={}
with patch.dict(os.environ):
    os.environ.pop("STALLS_PEERS",None)
    def cfg_lines(key):
        if key=="wharf-runs/ssh":
            return ["buildbox:","buildbox-ssh","# peer note"]
        if key=="regatta/fleet-ssh":
            return ["buildbox-antigravity:","antigravity@buildbox","# remote builder",
                    "buildbox-codex: codex@buildbox-ssh # remote builder alias",
                    "laptop-antigravity:","antigravity@localhost","# local builder",
                    "laptop-codex: codex@::1 # local ipv6 loopback",
                    "laptop-agy:antigravity@localhost", "laptop-gpt:codex@localhost",
                    "foreign-local:antigravity@localhost",
                    "foreign-v4:codex@127.0.0.1",
                    "foreign-v6:antigravity@::1",
                    "secnode-agent:secnode-ssh","laptop-peer:laptop-peer-ssh","other-user:bob@localhost"]
        return []
    with patch.object(stalls.helmlib._common(),"config_lines",side_effect=cfg_lines), \
            patch.object(stalls.helmlib,"host",return_value="laptop"):
        assert stalls.peers()=={"buildbox":"buildbox-ssh",
                                "buildbox-antigravity":"antigravity@buildbox",
                                "buildbox-codex":"codex@buildbox-ssh",
                                "laptop-antigravity":"antigravity@localhost",
                                "laptop-codex":"codex@::1", "laptop-agy":"antigravity@localhost",
                                "laptop-gpt":"codex@localhost"},stalls.peers()
    with patch.object(stalls.helmlib._common(),"config_lines",side_effect=cfg_lines), \
            patch.object(stalls.helmlib,"host",return_value="buildbox"):
        assert stalls.peers()=={"buildbox-antigravity":"antigravity@buildbox",
                                "buildbox-codex":"codex@buildbox-ssh"},stalls.peers()

import stalls_tick
s_agy={"class":"S6","host":"buildbox-antigravity","repo":"repo","topic":"vendor-build","branch":"claude/test/vendor",
       "key":["buildbox-antigravity","repo","vendor-build",None],"key_kind":"step","action":"raise","raise_to":"owner",
       "rule":"done, no hand-over: it waits for /finish","evidence":["record vendor.json"],"title":"repo · vendor-build",
       "plan":"ship-1","manager":"skipper-1","session":"vendor-run"}
s_cdx=dict(s_agy,host="buildbox-codex",key=["buildbox-codex","repo","vendor-build",None])
s_far=dict(s_agy,host="laptop",key=["laptop","repo","vendor-build",None])
s_other=dict(s_agy,host="otherbox-antigravity",key=["otherbox-antigravity","repo","vendor-build",None])
res_yard={"stalls":[s_agy,s_cdx,s_far,s_other],"unsure":[],"self_judging":[],"registry_torn":False,
          "hosts":["buildbox","buildbox-antigravity","buildbox-codex","laptop","otherbox-antigravity"],"notes":[]}
with patch.object(stalls_tick.helmlib,"host",return_value="buildbox"), \
        patch.object(stalls_tick.helmlib,"yard_hosts",return_value=({"buildbox"},False)):
    assert stalls.self_judging()==(set(),False)
    assert stalls_tick.acted_elsewhere(res_yard)=={"laptop","otherbox-antigravity"}
    mem=stalls_tick.Memory([])
    decs=[(s_agy,{"action":"raise","why":"vendor agy"},True),
          (s_cdx,{"action":"raise","why":"vendor cdx"},True),
          (s_far,{"action":"raise","why":"far"},True)]
    w,_=stalls_tick.wanted(res_yard,decs,mem,1000)
    assert {v["key"][0] for v in w.values()}=={"buildbox-antigravity","buildbox-codex"},w
    reported=[]
    log_file=os.path.join(os.environ["HOME"],"yard-stalls.jsonl")
    with patch.dict(os.environ,STALLS_LOG=log_file), \
            patch.object(stalls_tick,"mode",return_value=("armed","armed for test")), \
            patch.object(stalls_tick.stalls,"judge",return_value=dict(res_yard,stalls=[s_agy,s_far])), \
            patch.object(stalls_tick,"skipper_road",return_value={"plan":"ship-1"}), \
            patch.object(stalls_tick,"report",side_effect=lambda road,topic,status,prog,branch=None:(reported.append((topic,status,prog)) or 0)), \
            patch.object(stalls_tick,"escalate",side_effect=lambda r,d,m,t,**kw:[x[0]["host"] for x in d]):
        out=stalls_tick.tick(dry_run=False,peer=True)
    assert [x[0]["host"] for x in out["decisions"]]==["buildbox-antigravity"],out["decisions"]
    assert out["escalations"]==["buildbox-antigravity"],out["escalations"]
    assert len(reported)==1 and reported[0][:2]==("vendor-build","blocked"),reported
    assert len(stalls_tick.read_log(log_file))==1
with patch.object(stalls_tick.helmlib,"host",return_value="laptop"), \
        patch.object(stalls_tick.helmlib,"yard_hosts",return_value=({"buildbox"},False)):
    assert stalls.self_judging()==({"buildbox"},False)
    res_lap=dict(res_yard,self_judging=["buildbox"])
    assert stalls_tick.acted_elsewhere(res_lap)=={"buildbox","buildbox-antigravity","buildbox-codex"}
print("vendor records: passed")
PY
python3 "$T/vendor-records.py" "$B" "$QR" "$QB"
python3 "$B/../tests/test_builder_starved.py"
