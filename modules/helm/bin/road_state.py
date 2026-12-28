"""The state files of the tick's stall road that stand apart from its rows (stalls_tick.py): which rungs of a message
fired, and what a note on an issue still owes, with the one road that changes an issue's state (issue-loop S35)."""
import contextlib
import fcntl
import json
import os

import asklib
import helmlib

common = helmlib._common()


# issue-loop S35: an issue whose body names its writer changes state only by the core's note(): the row's note is posted,
# then the issue is settled from every writer's newest one. What a note still owes waits here, by issue and writer.
NOTE_SAYS = {"closed": "cleared", "open": "open"}
MACHINE_TITLE = "Queue: fleet:x ended (queue-failed)"   # reads silent wherever the class table reads
OWED_MAX = 5                # owed notes finished a pass, the longest untried first
OPEN_STATES = ("open", "class-changed", "stuck")   # a row's states while its issue is open (stuck: S8, one issue through a capped ship's episode)
OWED_WAIT = 6 * 3600        # an owed note that keeps failing is tried at doubling waits, up to this
NO_NOTE = "other writers' notes may hold it, and none of this row's can go out"   # nothing was tried: tidy's C9 spends no try on it


def read_rungs(path):
    """{ekey: {"first", "t" (last pass present), "src", "plan", "fired": {class: [via…]}, "tries": {class: {via: n}},
    "noroad": {class: [via…]} (said once to have no road, re-checked each pass), "asked": {class: [session…]} (the
    charterers the `charterer` rung reached: a partial push asks only the rest), "missed", "answered"}}: which
    of a message's rungs other than its issue machine's have fired, per class, so each fires once per message
    and class: a new class (a skipper's question escalated to the owner) fires its rungs afresh, a class seen
    before never again. Forgotten once the message is gone CLEAR_AFTER with its source read, or answered. An
    entry any field of which will not read (a hand edit, another version) is forgotten whole, read here once:
    its message starts afresh, never a pass that raises."""
    try:
        d = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in d.items() if rungs_entry_reads(v)} if isinstance(d, dict) else {}


def rungs_entry_reads(v):
    def num(x):
        return x is None or (isinstance(x, (int, float)) and not isinstance(x, bool))

    def per_class(x, each):
        return x is None or (isinstance(x, dict) and all(each(y) for y in x.values()))

    def vias(y):
        return isinstance(y, list) and all(isinstance(z, str) for z in y)
    return (isinstance(v, dict) and all(num(v.get(f)) for f in ("first", "t", "answered", "missed"))
            and all(v.get(f) is None or isinstance(v.get(f), str) for f in ("src", "plan"))
            and per_class(v.get("fired"), vias) and per_class(v.get("noroad"), vias) and per_class(v.get("asked"), vias)
            and per_class(v.get("tries"), lambda y: isinstance(y, dict) and all(num(z) and z is not None for z in y.values())))


def write_json(p, d):
    """D to P whole: a temporary file beside it, then a rename (a reader never sees half of it)."""
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(".%s.%d" % (p.name, os.getpid()))
    tmp.write_text(json.dumps(d, sort_keys=True))
    tmp.replace(p)


def phone_pushes(rows, t):
    """How many phone-reaching pushes (surfaces.PHONE) the road made in the hour before T: each row a push
    marks (`pushed`, its time, carried by every later copy of the row) counted once per key, rung and time."""
    import surfaces
    def recent(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool) and t - x < 3600
    sent = {(r.get("ekey"), r.get("rung"), r.get("via"), r.get("pushed")) for r in rows
            if recent(r.get("pushed")) and (r.get("via") or r.get("road")) in surfaces.PHONE}
    # an issue's comments (a clear's close, a follow-up close): a row's `commented`, its time, one push each
    said = {(r.get("ekey"), "commented", r.get("commented")) for r in rows if recent(r.get("commented"))}
    return len(sent | said)


def note_row(t, yard, num, kind):
    """The row of a comment on issue NUM that no row of its own counts as a push: closed, under a key of its own."""
    return {"t": t, "yard": yard, "ekey": "note:#%d" % num, "issue": num, "road": "github-issue", "state": "closed", "kind": "stall",
            "ladder": kind, "title": "note on #%d" % num, "commented": t, "why": "a note of its own"}


@contextlib.contextmanager
def lock(p):
    """One stall road at a time on this host: a non-blocking lock beside the log. Yields False when
    another tick holds it (that pass then calls nothing: two at once would open each issue twice)."""
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True
    finally:
        os.close(fd)


CLEAR_AFTER = 10 * 60   # a stall is gone once two passes this far apart both missed it


def followed(row):
    """The issues an open row follows that are still open: its `was` while `was_open`, then `also`."""
    return ([row["was"]] if row.get("was_open") and row.get("was") else []) + list(row.get("also") or [])


def unclosed(row, failed):
    """FAILED, and the issues an earlier cut pass of ROW's clear gave up on that it still follows."""
    return [n for n in row.get("close_failed_issues") or [] if n in followed(row) and n not in failed] + failed


def cut_row(row, rest, failed, note, **how):
    """ROW again where its clear ran out of the tick's time with REST of its issues not tried yet and FAILED refused (NOTE,
    the last one's error). A refusal spends the clear's one try: the next pass takes FAILED again, and one refused then is
    kept with the followed issues, carded, and no longer goes ahead of REST. With none refused no try is spent."""
    again = list(failed) if failed and not row.get("close_tries") else []
    given_up = [] if again else unclosed(row, failed)
    left = again + list(rest)
    held = left + given_up
    was = row.get("was") if row.get("was_open") and row.get("was") in held else None
    row = dict(row, was_open=True if was else None, also=[n for n in row.get("also") or [] if n in held and n != was] or None,
               close_left=left if again or row.get("close_tries") else None, close_tries=1 if again else row.get("close_tries"),
               close_failed=(note or row.get("close_failed")) if given_up else None, close_failed_issues=given_up or None,
               was_tries=1 if given_up else row.get("was_tries"),
               reopening=row.get("reopening") if row.get("reopening") in left else None, **how)
    return {k: v for k, v in row.items() if v is not None}


def woke(prev, w, prev_silent, w_silent, silent):
    """Whether a row's stall goes to an issue of its own though its class stands.

    A machine's card that is now the owner's (S5's owner is in its gate, not its class) is a move, open or closed: a new
    issue that mentions follows the silent one. Its own title must still read silent, or a pass whose class table does not
    read would file every card again (a joined row's issue is another's, silent or not). A stuck ship keeps one issue,
    where the owner's labels are read, and never one that others hold: an earlier episode's label may stand there."""
    if w.get("stuck") and prev.get("stuck"):
        return False
    if w.get("stuck") and prev.get("joined"):
        return True
    return bool((prev_silent or prev.get("joined")) and not w_silent and silent(prev.get("title")))


def move_words(from_cls, w):
    """What follows `The class moved`, which opens every such close: S13's table reads it. S5 keeps its class when its
    gate becomes the owner's, and so does a stall that becomes a stuck ship."""
    if from_cls != w["class"]:
        return "from %s to %s" % (from_cls, w["class"])
    return "to a ship stuck past its caps" if w.get("stuck") else "to the owner: it now waits on you"


def not_reopened(prev, t):
    """The closed row PREV once its issue was found closed under it and what comes next has to wait. That issue is no
    longer one whose close failed."""
    left = [n for n in prev.get("close_failed_issues") or [] if n != prev["issue"]]
    row = dict(prev, t=t, issue=None, reopened=None, why="#%s not reopened; what follows it waits" % prev["issue"],
               close_failed_issues=left or None, close_failed=prev.get("close_failed") if left else None)
    return {k: v for k, v in row.items() if v is not None}


def held_rows(rows):
    """({(ekey, issue): the subject that row's notes there name}, {(ekey, issue)} of the rows that joined another writer's
    issue (S36)), whatever the later rows of the key carry. An issue filed before S35 has no subject. By key as well as
    issue: two rows of this host may hold one issue, each by its own writer."""
    mine = [((r["ekey"], r["issue"]), r) for r in rows if isinstance(r.get("issue"), int)]
    return ({k: r["subject"] for k, r in mine if isinstance(r.get("subject"), dict) and r["subject"].get("writer")},
            {k for k, r in mine if r.get("joined")})


class Notes:
    """The topic notes of this host's rows: ASK is helm's bin/ask as a module, PATH the file of what they still owe."""

    def __init__(self, ask, path):
        self.ask, self.path = ask, path

    def read(self):
        """{"<issue> <writer>": {"owed": what note() left, "sent": its note went out or may have, "at", "tries", "kind",
        "silent", "ekey", "missed": the first pass its stall was gone}}; an entry that does not read is dropped."""
        try:
            d = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}
        return {k: v for k, v in d.items() if isinstance(v, dict) and common.owed_reads(v.get("owed"))
                and type(v.get("tries")) is int and isinstance(v.get("at"), (int, float))
                and isinstance(v.get("missed") or 0, (int, float))} if isinstance(d, dict) else {}

    def keep(self, key, owed, **how):
        """OWED kept under KEY with HOW, its other fields, or KEY forgotten where nothing is owed."""
        book = self.read()
        was = book.pop(key, None)
        if owed:
            book[key] = dict(how, owed=owed)
        if owed or was:
            write_json(self.path, book)

    def _answered(self, key, got, repo, how):
        """Keep what the answer GOT of a note() still owes, or forget it where its issue is gone for good: the answer."""
        gone = common.note_gone(self.ask.gh_api, repo, got.get("why"))
        self.keep(key, None if gone else got.get("owed"), **dict(how, sent=got.get("posted") is not False))
        return gone

    def set_state(self, number, state, text, held, t, w=None, kind="stall", silent=False, ekey=""):
        """(ok, why, said): issue NUMBER made STATE (closed or open) for one row, TEXT saying why; said: a comment went out.

        HELD, the subject the issue was filed under, names its writer: the row's note is posted, `cleared` or `open`, and
        the issue does what settle() says. ok is then True also where another writer's note or a person's reopen keeps the
        issue open, WHY saying so. An `open` that fails is None the first time (what is owed is finished next pass) unless
        nothing was posted, and while the issue does not read; False (someone else closed the issue, or it failed again and the
        issue is closed) is the caller's word to open a new one, and nothing of this row then waits on the old one. W is the wanted entry that is back.

        No HELD (an issue filed before S35, a guarded record), a repo that may no longer be named, or a host whose notes
        count for nothing: issue_state, as before. Where it does not read whether it may be named, a close goes that way
        too, and a reopen waits one pass; so does either while whose token this is does not read."""
        ask = self.ask
        shut = asklib.subject_shut(held) if held else True
        counts, unread = common.notes_count(ask.gh_api, ask.logbook()[0]) if not shut and (shut is False or state == "open") else (None, None)
        if shut or shut is None and state == "closed" or counts is False:
            repo, why = ask.logbook()
            if not repo:
                return False, why, False
            _, now, no = ask.gh_api("GET", "/repos/%s/issues/%d" % (repo, number))
            if no or common.issue_shared(now):   # issue_state would go over the other writers' notes (S36)
                return False, no or NO_NOTE, False
            ok, why = ask.issue_state(number, state, asklib.with_subject(w, text) if w else text)
            if ok:   # what a note of this row owed there is done with it, whether or not the row may still name its subject
                for k, v in self.read().items():
                    if v["owed"]["number"] == number and (held and v["owed"]["subject"]["writer"] == held.get("writer") or
                                                          ekey and v.get("ekey") == ekey):
                        self.keep(k, None)
            return ok, why, bool(ok or str(why or "").startswith("the %s:" % state))
        repo, why = ask.logbook()
        if not repo:
            return False, why, False
        key = "%d %s" % (number, held["writer"])
        left = self.read().get(key) or {}
        how = {"at": t, "tries": left.get("tries", 0) + 1, "kind": kind, "silent": bool(silent), "ekey": ekey}
        owed = left.get("owed") if (left.get("owed") or {}).get("repo") == repo else None
        subject = dict((asklib.filed_subject(w) if w else None) or held, writer=held["writer"], state=NOTE_SAYS[state])
        again = bool(owed) and state == "open" and owed["subject"].get("state") == "open"
        if shut is None or counts is None:   # tried again next pass; a second time a new issue opens, unless this one is open still
            if state == "closed" and left.get("sent") and owed and owed["subject"]["state"] == "cleared":
                self.keep(key, owed, sent=True, **how)   # known to be out: back() must still answer it with an `open`
            elif not again:
                self.keep(key, common.note_later(repo, number, subject, text, owed), sent=False, **how)
            why = "whether its repo may be named does not read" if shut is None else unread
            if state == "closed" or not again:
                return False if state == "closed" else None, why, False
            _, now, no = ask.gh_api("GET", "/repos/%s/issues/%d" % (repo, number))
            if no and not common.note_gone(ask.gh_api, repo, no):
                return None, why, False   # nor could a new issue be opened now
            still = not no and isinstance(now, dict) and now.get("state") == "open"
            return still, None if still else why, False

        def save(d):
            self.keep(key, d, **dict(how, sent=True))
        got = common.note_owed(ask.gh_api, repo, number, owed, ask, save) if again else {"verdict": "refused"}
        if got["verdict"] == "refused":   # nothing owed, or what was owed does not read
            got = common.note(ask.gh_api, repo, number, subject, text, ask, owed=owed if not again else None,
                              once=state == "closed", save=save)
        said = got["posted"] is True and not got.get("already") and not (again and owed.get("posted"))
        gone = self._answered(key, got, repo, how)
        if got["verdict"] == "stand":
            kept = state == "closed" and got["state"] == "open"
            return True, "left open: another note there, or a person's reopen, holds it" if kept else None, said
        if state == "closed" or got["verdict"] == "closed-under-me" or gone:
            return False, got["why"] or "someone else closed it", said
        if got["posted"] is not False and not again:
            return None, got["why"], said
        _, now, unread = ask.gh_api("GET", "/repos/%s/issues/%d" % (repo, number))
        if unread and not common.note_gone(ask.gh_api, repo, unread):
            return None, got["why"], said   # nor could a new issue be opened now
        if isinstance(now, dict) and now.get("state") == "open":
            return True, None, said   # its close never landed: the row stays on it, and finish() posts what is owed
        # given up: a new issue follows, so nothing of this row may keep, or bring back, the old one
        self._answered(key, common.note(ask.gh_api, repo, number, dict(subject, state="cleared"), "This goes on in a new issue.",
                                        ask, owed=got.get("owed"), once=True, save=save), repo, how)
        return False, got["why"], said

    def join(self, w, subject, prev, seen, t, kind, silent, hold, legacy=False):
        """W's stall, with no issue of its own yet or its class moved, takes part in its topic's open issue instead of
        opening one (issue-loop S36). SUBJECT: its own; PREV: its last row; SEEN: topic_issue's, one dict a pass; SILENT(title):
        whether an issue of that title was filed with no mention; HOLD(silent): why a comment holds now, or None. Returns
          {}                         open as before, `why` saying what kept it from joining, where something did;
          {"wait": why}              nothing opened and nothing joined this pass (`gone`: the row's own issue is closed under it);
          {"n": push()'s answer, "silent", "done"}   joined: `done` is called once the row that names the issue is written.

        A step or landing stall alone joins, its closer reading no other kind. One of the owner's classes joins no silent
        issue: its own must mention (R18). Nor does a stuck ship: an episode's labels are read on its own issue. A class move stays on the row's issue where other writers hold it too; one it
        holds alone is followed by a new one, as before. One whose comment did not go out there waits a pass, once."""
        topic = common.topic_of(subject)
        if not topic or w.get("stuck") or subject.get("kind") not in ("step", "landing") or not subject.get("writer"):
            return {}
        ask, repo = self.ask, self.ask.logbook()[0]
        if not repo:
            return {}
        if legacy and next((b for b in ask.notify_row("stall", helmlib.host())[1] if b != "banner" or ask.rung_road("banner")[0]), "") != "github-issue":
            return {}   # the host row's first road that delivers is a banner: no issue would open
        n, why = common.topic_issue(ask.gh_api, repo, topic, seen)
        own = prev.get("issue") if prev.get("state") in OPEN_STATES and not prev.get("transient") else None
        moved = bool(own) and (bool(prev.get("joined")) or seen["info"].get(own, {}).get("shared", False))
        if moved:
            n = own
        elif not n or n == own or n in followed(prev):
            return {"why": why}
        title = seen["info"].get(n, {}).get("title")
        quiet = silent(title) if title else bool(prev.get("silent"))
        if not silent(w["title"]) and (quiet or not silent(MACHINE_TITLE)):   # nor where the class table does not read
            if moved and seen["topics"].get(topic) not in (None, n):   # the topic's other open issue may be one that mentions
                return self.join(w, subject, dict(prev, state="closed"), seen, t, kind, silent, hold, legacy)
            return {}
        held = hold(quiet)
        if held:
            return {"wait": held}
        key = "%d %s" % (n, subject["writer"])
        left = self.read().get(key) or {}
        owed = left.get("owed") if (left.get("owed") or {}).get("repo") == repo else None
        waited = left.get("moved") or left.get("cls") and owed and not owed["posted"]   # its last try here came to nothing
        how = {"at": t, "tries": left["tries"] + 1 if waited else 1, "kind": kind, "silent": quiet, "ekey": w["ekey"], "cls": w["class"]}
        text = "%s on %s: %s\n\n%s\n\nThe yard's tick says so here when this clears." % (
            "Now" if moved else "Also", helmlib.host(), w["title"], "\n".join(w["body"]))

        def save(d):
            self.keep(key, d, **dict(how, sent=True))
        again = bool(owed and left.get("sent")) and owed["subject"]["state"] == "open"
        if again:   # one that names another class is not what is said now, nor, where the class stands, one that is out (a move of
            # the gate alone); out for a class the row does not say yet, a pass was cut before its row. By class: a title may hold an age
            again = left.get("cls", None if moved else w["class"]) == w["class"] and \
                not (moved and owed["posted"] and prev.get("class") == w["class"])
        got = common.topic_join(ask.gh_api, repo, n, subject, text, ask, owed=owed, save=save, again=again)
        if got["joined"]:
            seen["info"].setdefault(n, {"title": title or ""})["shared"] = True
            return {"n": {"road": "github-issue", "issue": n, "said": "joined #%d" % n}, "silent": quiet,
                    "done": lambda: self._answered(key, got, repo, how)}
        gone = self._answered(key, got, repo, how) or got["state"] == "closed" or got["verdict"] == "closed-under-me"
        if moved and not gone and how["tries"] < 2:   # refused, or it cannot be told
            self.keep(key, got["owed"] or common.note_later(repo, n, dict(subject, state="open"), text),
                      sent=got["joined"] is None, moved=True, **how)
            return {"wait": "#%d: %s" % (n, got["why"])}
        if got["joined"] is None and not moved and how["tries"] < 2:
            return {"wait": "#%d: %s" % (n, got["why"])}
        if moved and seen["topics"].get(topic) not in (None, n):   # another issue of the topic is open: that one, before a new one
            j = self.join(w, subject, dict(prev, state="closed"), seen, t, kind, silent, hold, legacy)
            return dict(j, gone=True) if gone and j.get("wait") else j
        seen["topics"].pop(topic, None)   # closed, or not to be written to: no other record of the pass asks it again
        return {"why": "#%d not joined (%s)" % (n, got["why"] or "someone else closed it")}

    def back(self, number, held, cut=False):
        """Whether issue NUMBER, its close still owed as its stall comes back, needs the row's `open` note: its `cleared`
        went out, or may have. One that never did is forgotten. CUT asks for a row that knows of no close: a pass was killed
        between the note and the row, so only a `cleared` counts."""
        key = "%d %s" % (number, (held or {}).get("writer"))
        left = self.read().get(key)
        if cut and left and left["owed"]["subject"]["state"] != "cleared":
            return False
        if left and not left.get("sent") and not left["owed"].get("mark") and left["owed"]["subject"]["state"] == "cleared":
            self.keep(key, None)
            return False
        return bool(left)

    def unmoved(self, number, held):
        """The row on issue NUMBER (None: nothing to do) is in its old class again: the class move whose comment did not go
        out there is over, so a later one has its first try again."""
        key = "%s %s" % (number, (held or {}).get("writer"))
        left = (self.read().get(key) or {}) if number else {}
        if left.get("moved") and left["tries"]:
            self.keep(key, left["owed"], **dict({k: v for k, v in left.items() if k != "owed"}, tries=0))

    def finish(self, t, held, late, rows, stands, pushed, append):
        """Finish the owed notes no road of this pass took up: each whose wait is over, HELD(kind, silent) allowing. ROWS:
        the newest row of each key. STANDS(ekey): whether that key's stall is still there, None where this pass cannot
        tell. One pass's absence is no clear: the note remembers it, and goes by a second one CLEAR_AFTER later. "unlanded",
        a run the scan skips for its age alone: its row is open again, as no later pass finds its stall, until its branch lands.

        A `cleared` one waits while an open row names its issue: that row's close, or its stall's return, is still to
        come. An `open` one is finished where an open row names its issue, left to the row's own reopen while its stall
        may stand, and else cleared: no row would be left to close the issue it opens. One that would name a repo fenced
        since is dropped, and so is every one on a host whose notes no longer count: its row stays carded, as before S35, and
        no later close is made that could go over a person's word. PUSHED(number, kind): a note that only now reached a
        phone. APPEND(row): a row again, without the failed close that is made now."""
        gone = set()
        for key, v in self.read().items():
            row, missed = rows.get(v.get("ekey")) or {}, v.get("missed")
            if v["owed"]["subject"].get("state") == "open" and row.get("issue") == v["owed"]["number"] and row.get("state") not in OPEN_STATES:
                there = stands(v["ekey"])
                if there == "unlanded":
                    if row.get("state") == "closed":
                        n, left = row["issue"], row.get("close_failed_issues") or []
                        row = dict({k: x for k, x in row.items() if k not in ("close_failed", "close_failed_issues", "commented")},
                                   t=t, state="open", reopening=n, also=[x for x in left if x != n] or None, why="its reopen is being finished")
                        rows[v["ekey"]] = {k: x for k, x in row.items() if x is not None}
                        append(rows[v["ekey"]])
                elif there is False and missed and t - missed >= CLEAR_AFTER:
                    gone.add(key)
                elif there is not None and there == bool(missed):   # back, or missed for the first time
                    self.keep(key, v["owed"], **dict({k: x for k, x in v.items() if k != "owed"}, missed=None if there else t))
        due = [(v["at"], k, v) for k, v in self.read().items() if t - v["at"] >= min(OWED_WAIT, 300 * 2 ** min(v["tries"] - 1, 10))]
        ask, done = self.ask, 0
        counts = None if late() or not due else common.notes_count(ask.gh_api, ask.logbook()[0])[0]
        if counts is None:
            return
        for _, key, v in sorted(due, key=lambda x: x[:2]):
            if done >= OWED_MAX or late():
                break
            owed, ekey, silent = v["owed"], v.get("ekey"), bool(v.get("silent"))
            n, repo, row = owed["number"], owed.get("repo"), rows.get(ekey) or {}
            names, opens = row.get("issue") == n, owed["subject"].get("state") == "open"
            live = names and row.get("state") in OPEN_STATES
            shut = asklib.subject_shut(owed["subject"])
            names_it = opens or not owed.get("posted")   # finishing it posts a comment that names its repo
            if shut and names_it and live and counts:
                continue   # its row's own close or reopen says it, with no subject
            if shut and names_it or not counts:
                self.keep(key, None)
                continue
            if held(v.get("kind") or "stall", silent) or shut is None or live and not opens or \
                    opens and names and not live and key not in gone:
                continue
            if v.get("moved") and live:
                continue   # a class move's comment: join() alone says it, with what the stall is by then
            if opens and ekey and not names and row.get("state") not in OPEN_STATES and stands(ekey) is not False:
                continue   # its stall is there and has no row yet: join() finishes it, once its turn comes
            done += 1
            if not ekey:
                self._alone(key, v, t)
                continue
            how = dict({f: v.get(f) for f in ("kind", "silent", "ekey", "missed")}, at=t, tries=v["tries"] + 1)

            def save(d, key=key, how=how):
                self.keep(key, d, **dict(how, sent=True))
            self.keep(key, owed, **dict(how, sent=v.get("sent")))   # the try counts though a kill cuts it: the next waits longer
            if opens and live or shut:
                got = common.note_owed(ask.gh_api, repo, n, owed, ask, save)
            else:
                got = common.note(ask.gh_api, repo, n, dict(owed["subject"], state="cleared"),
                                  "Cleared on %s: gone before its reopen was settled." % helmlib.host() if opens else owed["text"], ask, owed=owed, once=True, save=save)
            if opens and live and row.get("joined") and (got["verdict"] == "closed-under-me" or got["posted"] is False):
                # closed by someone else as this row joined it: as an open that failed, the next pass opens or joins another
                rows[ekey] = dict(row, t=t, transient=True, why="#%d was closed under it" % n)
                append({k: x for k, x in rows[ekey].items() if k != "retried" and x is not None})
            gone_for_good = self._answered(key, got, repo, how)
            if gone_for_good or not got["owed"] and (got["state"] == "closed" or got["verdict"] == "stand" and not (opens and live) and self._shared(repo, n)):
                self._closed(rows, ekey, n, append)   # said, on an issue others hold too: its close is theirs now
            if got["posted"] is True and not got.get("already") and not silent and (not owed.get("posted") or opens and not live):
                pushed(n, v.get("kind") or "stall")

    def _shared(self, repo, number):
        """Whether other writers hold issue NUMBER too, as it reads now; False where it does not."""
        return common.issue_shared(self.ask.gh_api("GET", "/repos/%s/issues/%d" % (repo, number))[1])

    def finish_alone(self, t):
        """Tidy's own turn at what its closes still owe (the notes with no row's key), as its host may run no tick: the
        marker of a close above all, which reads as a person's until its marker names it."""
        left = [(k, v) for k, v in self.read().items() if not v.get("ekey") and t - v["at"] >= 300]
        if left and common.notes_count(self.ask.gh_api, self.ask.logbook()[0])[0]:
            for key, v in left[:OWED_MAX]:
                self._alone(key, v, t)

    def _alone(self, key, v, t):
        """Finish V, a note tidy left: only what its comment, already out, still asks, judged by every writer's newest note.
        One that never went out is dropped: tidy's next pass reads the landing again, and a stall back since stays open."""
        owed = v["owed"]
        if not owed.get("posted"):
            self.keep(key, None)
            return
        how = dict({f: v.get(f) for f in ("kind", "silent", "ekey")}, at=t, tries=v["tries"] + 1)
        self.keep(key, owed, **dict(how, sent=True))
        got = common.note_owed(self.ask.gh_api, owed["repo"], owed["number"], owed, self.ask, lambda d: self.keep(key, d, **dict(how, sent=True)))
        self._answered(key, got, owed["repo"], how)

    @staticmethod
    def _closed(rows, ekey, number, append):
        """The close of issue NUMBER that EKEY's newest row says failed is made: that row again without it, for the board."""
        row = rows.get(ekey) or {}
        left = row.get("close_failed_issues") or []
        if row.get("state") == "closed" and number in left:
            left = [n for n in left if n != number]
            rows[ekey] = dict({k: v for k, v in row.items() if k != "close_failed" or left}, close_failed_issues=left or None)
        elif row.get("state") in OPEN_STATES and number != row.get("issue") and \
                (number in (row.get("also") or []) or row.get("was_open") and number == row.get("was")):
            also = [n for n in row.get("also") or [] if n != number] or None   # one it followed: no longer left open
            was = row.get("was_open") if number != row.get("was") else None
            rows[ekey] = dict(row, also=also, was_open=was, was_tries=row.get("was_tries") if also or was else None)
        else:
            return
        append(rows[ekey])
