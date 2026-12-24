#!/usr/bin/env python3
"""force_mark: the owner's typed message asking for force marks the session for one force run.

UserPromptSubmit. dispatch-queue S4 (docs/dispatch-queue-2026-10-25.md, D3-A; the contract's
"Priorities and the force"): `dispatch --priority force` from an attended session passes only on the
owner's words, and this hook is how dispatch hears them. A prompt whose own words ask for force (PHRASE:
"use the force", or force or forcing as a word, any case; since 2026-10-30, the owner's words
in any wording) writes the mark, `force/<session_id>` in run-seed's cache folder (dispatch's
$cache); every other prompt the owner types in that session removes it, so the mark lives for the turn the owner said it in. dispatch spends
it on use: one phrase, one run. What pushes the run's own branch through (requeue, landing, resume) keeps its rank,
force included (priority-carry; the owner, 2026-12-19); a --next of a force run is still high.

Not the owner's words, so no mark (the frame filters):
- a prompt carrying `agent_id` (a subagent's), which neither writes nor clears the session's mark, or
  starting `<task-notification` or `<agent-message`;
- hail's frame (`HAIL event|report|ask|moved from … — `) and sessionpipe control's (`Message via <host>
  (sessionpipe control, …):`), on any line: a peer's or a device's message relayed into the prompt, and
  every line after the frame is that message, never the owner's;
- the phrase inside quotes ("…", '…', “…”, ‘…’, `…`), a fenced block, a `>` quote line, a
  `<pasted_content>` block or a `<system-reminder>` block: text the owner pasted or quoted, never said.

Two wider grants beside the one-run mark (the owner, 2026-12-18: "let the current enablement work as right now";
the session's own judgement is still what picks force for each item, under the owner's instructions):
- many: a message whose every asking mention takes several items next ("force them all", "force both", "force all
  three", "use the force on all of them", "force the fixes": MANY) writes the mark with a `multi` line; it passes
  as a one-run mark does, and dispatch-queue's spend leaves it unspent while its turn stays open (turn_open_since:
  no turn ended since the mark, and no revoke typed mid-turn, while "also force s5" adds; MARK_AGE bounds it only where
  no transcript reads), so every force put of that turn passes; a many word typed mid-turn, heard from the
  transcript, is likewise never spent within its turn;
- standing: a message sent between turns that is exactly "use the force" (any case, a full stop or ! allowed;
  EXACT, judged on the prompt with only VS Code's open-file block cut, so a selection, quoted or pasted item
  beside it is no exact message; typed mid-turn no hook runs, and it reads as one run) writes `force/<session_id>.standing` and no
  one-run mark; no other prompt clears it and nothing spends it: the session forces at its own discretion until
  the owner revokes it, erring to revoke (refuses_force: "stop the force", quoted too, or any force mention with a
  refusing or ending word within three words: "stop forcing", "no more force", "turn off the force", "don't force
  anymore"); dispatch-queue also reads a revoke typed mid-turn back from the transcript.
The hook says which grant it wrote or removed in one line of the prompt's context, so the session knows.

An unattended session (CLAUDE_UNATTENDED) is never marked: its prompt is dispatch's, not the owner's.
checkpoint.py denies every session a hand write of the mark's folder (FORCE_DIR) and a run of this hook
by hand, so no session writes one by accident (checkpoint guards accidents: a path spelled through `cd` or a
variable passes). A negated phrase ("don't use the force") is no mark. A prompt that is
not the owner's (a notification, an agent message, a frame from its first line) leaves the mark as it is.
Wiring: one line in the overlay's `bootstrap.sh --hooks` (S4), on every host.

The overrule mark (scope-judge-override, 2026-11-19), the same road for a second word: a prompt whose own
words say override or overrule (the bare verb, OVERRULE) writes `overrule/<session_id>` beside the force folder,
and every other prompt the owner types removes it, as above, and pickup's leak record beside it
(`<session_id>.leak`), so only the owner's very next prompt after a refused leak can answer it. Its one reader is
`pickup seed --from --override`,
which accepts the brief judge's `leak` on it (never a scan hit) and spends it. The frame filters, the quote cuts,
the negation window, the question veto and the talk-about skips are the force mark's; the flag named
(`--override`) and the feature's nouns (the override mark, flag, word) are talk, never an ask. The owner's word
for the owner's own reason: the mark says "the owner said overrule this turn", and the session still has to
choose `--override` for the brief the owner meant. checkpoint denies a hand write of this folder too.

Never exits non-zero (exit 2 on UserPromptSubmit erases the prompt), stdlib, Python 3.9.
Tests: modules/wharf-runs/tests/test_priority.sh. No seam: the folder is under HOME, as dispatch reads it.
"""
import json
import os
import bisect
import re
import sys
from pathlib import Path

# Any wording that asks for force, not one phrase (the owner, 2026-10-30: "accept any phrase that suggests use
# of force … I don't want to rewrite my words for your convenience"): "use the force", "force it", "help force
# anything", "forcing it through". The landing review's cases settled what is no ask: a flag or a rank named
# (`--force`, `--priority force`), a word inside another (workforce, forceful), a description ("forced to
# rebase", "brute force"), and git's and the OS's own force verbs, with any spacing or dash between. The third
# review: a verb matches as a prefix (force-pushed, force quits), and the feature's own nouns (the force mark,
# floor, rank, force-ok) and "the/a force" are talk about force, not an ask; the rank named is judged on the
# text before it (RANK: any spelling of `--priority`). Dashes count as an
# ASCII one: an autocorrected —force or –force is the flag named (the fourth landing review, 2026-10-31).
VERBS = (r"push|pull|quit|kill|reload|update|delete|restart|reboot|stop|close|remove|rm|with-lease|merge|"
         r"checkout|add|unlink|eject|unmount|shutdown|install|uninstall|refresh|sync|overwrite|"
         r"reinstall|recreate|rebuild|reset|unwrap|fetch|clean|rebase|commit|tag|link|move|mv|exit|terminate|"
         r"renew|load|touch")
NOUNS = r"mark|marks|rank|entry|entries|floor|ok|flag|option|mode|field|be|majeure|multiplier"
PHRASE = re.compile(r"(?:\buse the |(?<![-\w—–])(?<!brute )(?<!\bthe )(?<!\ba ))forc(?:e|ing)\b"
                    r"(?![\s-]*(?:%s))(?![\s-]*(?:%s)\b)(?![=.]\w)" % (VERBS, NOUNS), re.I)
# the text just before a mention: the rank flag named (any dash or spacing) is talk, no ask; something chosen
# over force ("rather than force") refuses the whole message. Neither reaches across a comma, so "instead of
# waiting, force it" and "top priority: force queue-s4" still ask (the re-probe, 2026-10-30).
RANK = re.compile(r"(?:--?|[—–])priority[\s=:]*$", re.I)
OVER = re.compile(r"\b(?:instead of|rather than|anything but|other than)\s+(?:\w+\s+){0,2}$", re.I)
# a determiner beyond the/a, or a compound noun's head, before a mention is talk about force ("that force run",
# "your force check", "task force", "in force"; the fourth landing review, 2026-10-31): that mention is skipped
TALK = re.compile(r"\b(?:this|that|these|those|your|my|our|their|its|his|her|which|whose|task|police|air|armed|"
                  r"labou?r|work|in|de)\s+$", re.I)
# the many grant: the words right after an asking mention take several items ("force them all", "use the force on both")
# (no number, digits or spelled: "force 2" is item 2 of a list, "force five minutes from now" a time; the reviews)
# "the" before a plural takes several too ("force the fixes"; round 3, from the owner's own asks), never "the fix",
# "the class" (a double s)
MANY = re.compile(r"[ \t]+(?:on[ \t]+)?(?:all|them|both|each|every|everything|these|those|the rest|several|multiple|"
                  r"the[ \t]+[\w-]*[^s\W]s)\b", re.I)
# the standing grant: the whole message is the phrase; its end errs to revoking, quoted or not
EXACT = re.compile(r"\s*use the force[.!]?\s*", re.I)
STOP = re.compile(r"\b(?:stop|end|cancel|drop|no more)\b(?:\s+(?:using|the))*\s+forc(?:e|ing)\b", re.I)
IDE = re.compile(r"<(ide_[a-z_]+)>.*?</\1>", re.S)
# EXACT cuts only the file VS Code says is open: a selection beside the phrase names an item, one run (round 2)
OPENED = re.compile(r"<ide_opened_file>.*?</ide_opened_file>|<browser_instruction\b.*?</browser_instruction>", re.S)
LOOKBACK = 300   # chars of context read before a mention: the whole prefix per mention went quadratic on long prompts
HAIL_FRAME = re.compile(r"^[ \t]*HAIL (event|report|ask|moved) from .+ — ", re.M)   # bin/hail's KINDS (moved: keel's notice)
PIPE_FRAME = re.compile(r"^[ \t]*Message via \S+ \(sessionpipe control\b", re.M)   # sessionpipe's frame(), 0.x
NOT_OWNERS = ("<task-notification", "<agent-message")
# what the owner quoted or pasted rather than said: cut before the phrase is looked for
QUOTED = [re.compile(p, re.S) for p in (
    r"<pasted_content\b.*?</pasted_content>", r"<system-reminder>.*?</system-reminder>",
    # the browser client's boilerplate riding on a message (round 3): never the owner's words
    r"<browser_instruction\b.*?</browser_instruction>",
    # VS Code's blocks (an open file's path, a selection; the fourth landing review): keel's doc_answers cuts the same
    r"<(ide_[a-z_]+)>.*?</\1>",
    r"```.*?```", r"`[^`\n]*`", r"(?m)^[ \t]*>.*$",
    # a curly single quote closes at a ’ no letter follows: ‘don’t force it’ is one quote (the second landing review)
    r'"[^"\n]*"', r"“[^”\n]*”", r"‘[^\n]*?’(?!\w)", r"(?<!\w)'[^'\n]*'(?!\w)")]


def mark_dir():
    return Path.home() / "Library" / "Caches" / "run-seed" / "force"   # dispatch's $cache/force


def overrule_dir():
    return Path.home() / "Library" / "Caches" / "run-seed" / "overrule"   # pickup's overrule_mark()


# The owner's word to overrule the brief judge (the docstring's overrule mark): the bare verb, override or overrule,
# never a past or descriptive form ("overridden", "overrides", "overruled": talk about config, the landing review),
# never inside a longer word, never the flag named (`--override`, an autocorrected —override) or "the/an/no
# override", never the feature's own nouns or a config noun after it. A word in plain engineering talk ("override
# the default timeout") still marks: pickup takes the mark only when it is newer than the leak it refused, for those
# same bytes, so a word said before the owner saw the leak passes nothing.
OVERRULE = re.compile(r"(?<![-\w—–])(?<!\bthe )(?<!\ban )(?<!\bno )overr(?:ide|ule)\b"
                      r"(?![\s-]*(?:mark|marks|flag|option|word|field|rule|rules|switch|file|files|setting|settings|"
                      r"config|value|values|method|methods)\b)(?![=.]\w)", re.I)


def owners_words(prompt):
    """The prompt's own words with every quoted, pasted or framed part cut, or "" when the whole prompt is
    a frame or a notification (not the owner's message at all)."""
    p = prompt or ""
    if p.lstrip().startswith(NOT_OWNERS):
        return ""
    for rx in (HAIL_FRAME, PIPE_FRAME):   # a frame on any line: it and all after it are the relayed message
        m = rx.search(p)
        if m:
            p = p[:m.start()]
    for rx in QUOTED:
        p = rx.sub(" ", p)
    return p


# A refusal near the ask makes it no ask: a refusing word within WINDOW words either side of it, punctuation
# ignored. Two landing reviews (2026-10-30) found refusals a two-words-back check and then a per-clause check
# missed: "no force, high is enough", "Force? No.", "please don't, force is overkill", "Don't, under any
# circumstances, force it", "No need for high, force or critical". The window keeps the owner's own "do force
# priority instead - we want to get them as soon as possible, so they don't block other work" (its "don't" 13
# words on) an ask. Erring toward no mark costs the owner one retyped word. And the mark is a permission, not an
# order: a session still has to choose `--priority force` from what the owner asked. The third review: a
# contraction typed without its apostrophe ("dont force it") refuses too, a token starts at a letter so a
# straight-quoted 'don't force it' is read, a refusal just before any mention vetoes the whole message ("Never
# use force on these. … the force rank is only for outages."), and a mention in a question refuses the message
# ("why did you force it?"; "can you force it?" and "Should we force it? Yes, force it." err to none).
NEGATED = re.compile(r"^(?:no|not|never|without|avoid|avoiding|stop|quit|nor|neither|overkill|unnecessary|needless"
                     r"|skip|forget|nah|nope|except|excessive|hold"
                     r"|dont|cant|wont|isnt|arent|wasnt|werent|doesnt|didnt|shouldnt|wouldnt|couldnt|havent|hasnt"
                     r"|aint|neednt|\w+n['’]t)$", re.I)
WORD = re.compile(r"\w[\w'’-]*")
WINDOW = 6
VETO = 3   # a refusing word this close before any mention refuses the whole message


def says_force(data):
    return says(data, PHRASE)


def says_force_many(data):
    """A force ask whose every asking mention takes several items: the many grant (the docstring). One mention that
    asks for one item ("we could force them all, but let's just force s4"), or a plural the window refuses ("force
    s4 — forcing them all would be overkill"), keeps the message one run (round 2's review)."""
    words = owners_words(data.get("prompt"))
    asked = asks(data, PHRASE)
    return bool(asked) and all(MANY.match(words, m.end()) for m in asked)


FORCEW = re.compile(r"\bforc\w*", re.I)
ENDS = re.compile(r"^(?:halt|revoke|enough|off|anymore|cancel|end|drop)$", re.I)


def refuses_force(data):
    """The owner revokes the standing grant: "stop the force" anywhere, quoted too (raw, VS Code's blocks cut), or any
    force mention in the owner's own words with a refusing or ending word within three words either side. Errs to
    revoking: a word about force that only seems to refuse costs one retyped "use the force" (round 2's review)."""
    if STOP.search(IDE.sub(" ", data.get("prompt") or "")):
        return True
    words = owners_words(data.get("prompt"))
    toks = [(m.start(), m.group()) for m in WORD.finditer(words)]
    starts = [at for at, _ in toks]
    for m in FORCEW.finditer(words):
        i = bisect.bisect_left(starts, m.start())
        if any(NEGATED.match(w) or ENDS.match(w) for _, w in toks[max(0, i - 3):i] + toks[i + 1:i + 4]):
            return True
    return False


def standing(data):
    """'start' for a message that is exactly "use the force" (EXACT on the prompt with only VS Code's open-file
    block cut: a selection or quoted item beside the phrase makes no exact message), 'stop' when the owner revokes
    it (refuses_force), else None."""
    if refuses_force(data):
        return "stop"
    return "start" if EXACT.fullmatch(OPENED.sub(" ", data.get("prompt") or "")) else None


def says_overrule(data):
    return says(data, OVERRULE)


def says(data, phrase):
    """Does the prompt's own words ask for PHRASE (force, or overrule): the frame and quote cuts, the talk
    skips, the question and refusal vetoes, the negation window, all one rule for both marks."""
    return bool(asks(data, phrase))


def asks(data, phrase):
    """The mentions of PHRASE that ask (says()'s rule), or [] when none does or a veto refuses the message."""
    words = owners_words(data.get("prompt"))
    toks = [(m.start(), m.group()) for m in WORD.finditer(words)]
    starts = [at for at, _ in toks]
    asked = []
    for m in phrase.finditer(words):
        before = words[max(0, m.start() - LOOKBACK):m.start()]
        if RANK.search(before) or TALK.search(before):
            continue
        if OVER.search(before):
            return []
        sentence = (re.search(r"[^.!?\n]*$", before).group()
                    + re.match(r"[^.!?\n]*[.!?]?", words[m.start():m.start() + LOOKBACK]).group())
        if sentence.rstrip().endswith("?"):
            return []   # a question about force vetoes the message: "is force needed? I doubt force helps"
        i = bisect.bisect_left(starts, m.start())
        if any(NEGATED.match(w) for _, w in toks[max(0, i - VETO):i]):
            return []
        near = toks[max(0, i - WINDOW):i] + toks[i:i + WINDOW + (3 if m.group().lower().startswith("use") else 1)]
        if not any(NEGATED.match(w) for _, w in near):
            asked.append(m)
    return asked


def not_owners(prompt):
    """The whole prompt is someone else's: a notification, an agent message, a frame on its first line."""
    s = (prompt or "").lstrip()
    return s.startswith(NOT_OWNERS) or bool(HAIL_FRAME.match(s) or PIPE_FRAME.match(s))


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return
    if os.environ.get("CLAUDE_UNATTENDED") or data.get("agent_id") or not_owners(data.get("prompt")):
        return   # dispatch's prompt, a subagent's, a notification or a frame: not the owner typing, no turn of theirs to end
    sid = str(data.get("session_id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", sid):
        return
    told = []
    s = None
    try:
        s = standing(data)
        f = mark_dir() / (sid + ".standing")
        if s == "start":
            mark_dir().mkdir(parents=True, exist_ok=True)
            f.write_text("%s\n" % (data.get("cwd") or ""))
            told.append("force mark: standing grant on — you may dispatch --priority force at your own discretion, "
                        "under the owner's instructions, until the owner says \"stop the force\".")
        elif s == "stop" and f.exists():
            f.unlink()
            told.append("force mark: standing grant off — force again needs the owner's word.")
    except OSError:
        pass
    for d, said in ((mark_dir(), says_force), (overrule_dir(), says_overrule)):
        try:
            f = d / sid
            # the standing grant stands for its own turn too: no one-run mark beside it, so a revoke typed mid-turn
            # (read back from the transcript) leaves nothing that still passes (round 2's review)
            if said(data) and not (said is says_force and s == "start"):
                d.mkdir(parents=True, exist_ok=True)
                many = said is says_force and says_force_many(data)
                f.write_text("%s\n%s" % (data.get("cwd") or "", "multi\n" if many else ""))
                if many:
                    told.append("force mark: this turn's mark covers every item the owner named or you proposed — "
                                "each may go --priority force; it ends with this turn (the owner's next message "
                                "between turns, a revoke typed mid-turn, or the turn's end).")
            else:
                if f.exists():
                    f.unlink()
                # pickup's leak record beside the overrule mark: a prompt that is no overrule ends the leak's turn,
                # so only the owner's very next prompt after a refusal can answer it (the landing's narrow review)
                leak = d / (sid + ".leak")
                if said is says_overrule and leak.exists():
                    leak.unlink()
        except OSError:
            pass   # a hook never costs the owner the prompt
    if told:
        print("\n".join(told))   # UserPromptSubmit's stdout joins the prompt's context


if __name__ == "__main__":
    try:
        main()
    except Exception:  # cq: broad-silent the hook's boundary: a mark not written never fails the prompt
        pass
    sys.exit(0)
