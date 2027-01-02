#!/usr/bin/env bash
# rabbit-holes S3 (docs/rabbit-holes-2026-11-02.md, D3-A): the pick class of an answer (`pick_of`: letter,
# recommended, none), intake's reopen of a no-pick answer (merge, `keel pull`), `lint --strict`, `parse` and
# `status --json`, and the hold `keel held` reads from git — released only by the owner's new Answer or a
# `Design-pass:` commit, never a builder's reply. The classifier's cases are the hand-check's set
# (docs/rabbit-holes-2026-11-02/out/answers-handcheck.md): its 5 true no-picks and its false positives, each
# answer's words kept, names and hosts made generic. And S8's hold: a land and split's step waits on a fresh
# architect's design pass of its `## Split from S<n> into S<m>` section (keel held, the Course card).
# keel-answer-shapes S2 (docs/keel-answer-shapes-2026-11-25.md): a `Pick: any` item's set, its closed grammar (the
# design's reference reader's cases), the tool takes, lint's dated rules and a raw set committed on GitHub holding
# nothing. keel-letter-condition: the owner's `B - <words>`, a closed shape then intake's judged line, its corpus
# (bench/letter-conditions.jsonl) through a stand-in gate, and every road that fails closed (reopened, held in git). Scratch repos only; no network.
#   bash modules/keel/tests/picks.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
T=$(mktemp -d); T=$(cd "$T" && pwd -P); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
. "$(dirname "$0")/config.sh"; keel_config "$T/config"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_SESSION_ID CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
export MEMO_STATE_DIR="$T/state" MEMO_SHEEP_STATE="$T/sheep" MEMO_SHEEP_BIN="" SPACESHEEP_KEY=
export GIT_CONFIG_GLOBAL="$T/gitconfig"
printf '[user]\n\tname = Test\n\temail = t@example.com\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); fi; }
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }
AGENT="Co-Authored-By: Claude <noreply@anthropic.com>"

echo "the pick class: the hand-check's set and the basics"
cat > "$T/classes.py" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader
sys.argv = ["keel"]
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
ab = [("A", "one road"), ("B", "another road")]
abc = ab + [("C", "a third way")]
nine = abc + [(x, "road " + x) for x in "DEFGHI"]
cache = [("A", "keep the cache layer"), ("B", "drop the cache entirely")]
five = abc + [("D", "a fourth"), ("E", "a fifth")]
node = [("A", "run it on the node"), ("B", "rent a cloud VM"), ("C", "keep the cache layer")]
cv = [("A", "rent a cloud VM"), ("B", "a cron job on the node"), ("C", "do nothing for now")]
echoed = [("A", "keep it"), ("B", "drop it"), ("C", "neither: a design pass first")]
topic = [("A", "name it by `<topic>` alone"), ("B", "name it by date and topic")]
longo = [("A", "Rent a cloud VM for the node"), ("B", "A cron job on the Mac"), ("C", "Hold the step in dispatch until the owner answers again")]
land = [("A", "`/finish`'s own review: land the branch through `/finish`"), ("B", "one more dispatched fix round first")]
cases = [
    # the 5 true no-picks (hand-check): none
    ("none", [("A", "a runner on the Mac"), ("B", "a GCP VM"), ("C", "wait")],
     "Let's configure this on the rented VM, that's the one I already have."),
    ("none", [("A", "not now"), ("B", "step up to Max"), ("C", "never")], "I'm already on Max"),
    ("none", [("A", "$190 a month"), ("B", "$120 a month"), ("C", "A, with the challenger monthly")],
     "you can be more relaxed with budget, up to $10 effective on Claude, up to $150 list on Codex"),
    ("none", [("A", "the framework, the rules repo and the profile"), ("B", "plus the knowledge layer"), ("C", "plus the lab")],
     "Everything non-confidential, including the vault"),
    ("none", [("A", "the node pulls"), ("B", "an offer on the fleet ref"), ("C", "the Mac pushes")],
     "I don't like any of these options, but maybe I don't understand. The finish should be handled like any other task"),
    # the hand-check's false positives: picks
    ("recommended", [("A", "type /finish in this branch's session now"), ("B", "hold it: review the list edit first")],
     "land everything, you're a manager, please finish this build for me."),
    # S6: a chat relay picks what its quote picks, the whole line a closed shape ("— applied" at most after it): none here
    ("none", [("A", "S7 writes the viewer key into the config"), ("B", "leave it unset until the joint test")],
     'Sam, in the managing session\'s chat, 2026-10-21: "Every save taken in, just record who made it." — so the key stays unset'),
    ("none", [("A", "the managing session runs /finish now"), ("B", "hold it until S6 is ready")],
     'Sam, in the managing session\'s chat, 2026-10-21: "can you dispatch those finishes to the other Mac?" — applied'),
    ("none", [("A", "carry them to S6 and S7"), ("B", "fix them on this branch first")],
     'Sam, in the managing session\'s chat, 2026-10-22, picked "Land now, fix before arming": this branch lands now'),
    # the basics
    ("letter", ab, "B"), ("letter", ab, "**A**"), ("none", ab, "Option B — with a twist of my own"),
    ("letter", ab, "go with B, but later"), ("letter", ab, "another road, please"),
    ("letter", ab, "Taken unattended (Sam's yolo, 2026-10-30): A — one road"),
    ("letter", ab, "Taken in chat (Sam, 2026-10-19T10:00Z): B — another road"),
    ("recommended", ab, "as recommended"), ("recommended", ab, "yes"),
    ("none", ab, "yes, but rather a third road"), ("none", ab, "neither"), ("none", ab, "a fourth host, not these"),
    (None, ab, ""), (None, [], "yes"),
    # round 1's review: a refusal is none even where it names the letters, an option's words or the recommendation
    ("none", abc, "Neither A nor B nor C: the finish is a task like any other"), ("none", abc, "None of A, B, C"),
    ("none", abc, "I don't like A, B or C"), ("none", abc, "Not B. Something simpler."),
    ("none", abc, "A simpler road: a cron job"), ("none", abc, "Neither. A cron job is enough"),
    ("none", abc, "the recommendation misses the point"), ("none", abc, "not another road, something else"),
    ("none", abc, "As I said in the chat, none of these"), ("none", abc, "ok no, do something else"),
    ("none", abc, "Yes, I don’t like it though"),
    ("none", abc, "A is fine for now, let's revisit later"), ("none", abc, "D1: B, with a note"),
    ("letter", abc, "go with A for now"), ("none", abc, "as recommended — the build's manager took it"),
    ("recommended", abc, "Taken unattended (Sam's yolo, 2026-11-03): the one that keeps the cache"),
    # round 2's: the article before any word, a refusal of every option beats a leading letter, more refusal words
    ("none", abc, "A UI-only fix, none of these"), ("none", abc, "A 4th option: rewrite"),
    ("none", abc, "A, but none of these really"), ("none", cache, "I don't want to keep the cache layer"),
    ("none", cache, "Never drop the cache entirely"), ("letter", abc, "A it is"),
    ("none", abc, "B, I don't like the dependency on the laptop, but it is the simplest"),
    # round 3's (the landing review): a letter refused beside the one picked, the recommendation with a clause,
    # a lowercase letter; a go-ahead that names the owner's own option is none
    ("letter", abc, "A over B"), ("letter", abc, "Prefer A over C"), ("letter", abc, "Let's do B, not C"),
    ("none", abc, "Go with B but skip the docs part"), ("letter", abc, "A rather than B"),
    ("none", abc, "I don't like A, go with B"),
    ("letter", abc, "b"), ("none", abc, "a, with the tweak"),
    ("none", abc, "Recommended, with a test too"), ("recommended", abc, "the recommended one"),
    ("recommended", abc, "+1"), ("none", abc, "Recommended is wrong"), ("none", abc, "I don't want to pick A or B"),
    ("none", abc, "Go with the rented VM I already have"), ("none", abc, "Do it on the rented VM"),
    ("none", abc, "OK, use the rented VM"), ("none", abc, "Fine, put it in the core"),
    ("none", abc, "Sure — a cron job on the node"), ("none", abc, "Land it as a plugin of its own"),
    ("none", abc, "Proceed with a third approach: a cron job"), ("none", abc, "a cron job is enough"),
    # round 4's: words right after a letter that refuse it, a recommendation that refuses every option, the
    # owner's own mention of a chat (a relay has a name and its comma first)
    ("none", abc, "C is too complex, I'd rather do something simpler"), ("none", abc, "B misses the point"),
    ("none", abc, "A is wrong"), ("none", abc, "Option B is wrong"), ("none", abc, "B is out; go with A"),
    ("none", abc, "Recommendation: none of these work"), ("none", abc, "Recommended, but none of these work"),
    ("none", abc, "Recommendation: neither"), ("none", abc, "Recommended, but skip the docs"),
    ("none", abc, "As I said in the chat: a cron job on the node"),
    ("none", abc, "Per our discussion in chat: use the rented VM"),
    ("none", abc, "As discussed in a chat with Sam: drop it entirely"),
    ("letter", abc, "A sounds good, but later"),
    # round 5's: a refusal past a list of letters or a quantifier, "not a …", more refusal words, a list "both" of
    # which is no single pick, and the owner's own "As I said, in the chat:" (a relay carries a date)
    ("none", abc, "A and B are both wrong: do a cron job"), ("none", abc, "Both A and B miss the point"),
    ("none", abc, "A, B or C — all too complex"), ("none", abc, "A or B — neither works, a cron job"),
    ("none", abc, "B is the wrong road"), ("none", abc, "B — no, a cron job"), ("none", abc, "B? Nope. A cron job."),
    ("none", abc, "A? B? Neither, a cron job"), ("none", abc, "Drop A"), ("none", abc, "Ditch C, rethink"),
    ("none", abc, "B would break the queue"), ("none", abc, "A is a non-starter; a cron job"),
    ("none", abc, "C — not a chance"), ("none", abc, "C is not a road I want"),
    ("none", abc, "As I said, in the chat: a cron job on the node"), ("none", abc, "Yes, in the chat: a fourth road"),
    ("none", abc, "Why not just drop it? A and B both add a road"), ("none", abc, "A and B both add a road; drop it"),
    ("letter", abc, "A, not B"), ("letter", abc, "B — not C"), ("none", abc, "Both A and B"),
    # an option's own text echoed after its letter is no refusal ("B — no" where B reads "no": a light take)
    ("letter", [("A", "yes"), ("B", "no")], "Taken in chat (Sam, 2026-10-16T08:00Z): B — no"),
    ("letter", [("A", "yes"), ("B", "no")], "B — no"),
    # the landing review's second fix round: a pick is a shape on keel's lists, everything else none (AGENTS.md's
    # trap on a matcher that grants a permission). Item 1's probes, the reviewers' false picks: none
    ("none", abc, "None. B is closest but wrong"), ("none", abc, "(B) is too complex"), ("none", abc, "B) is wrong, do a cron job"),
    ("none", abc, "B is too complex"), ("none", five, "e.g. a cron job"), ("none", five, "E.g. a cron job"),
    ("none", node, "don't run it on the node"), ("none", node, "We shouldn't keep the cache layer"),
    ("none", node, "No need to rent a cloud VM"), ("none", node, "Against: rent a cloud VM"),
    ("none", abc, "Is B really needed?"), ("none", abc, "What does B cost?"), ("none", abc, "B? Why not A?"),
    ("none", abc, "I hate A, B and C"), ("none", abc, "I dislike A"), ("none", abc, "I reject A and B"),
    ("none", abc, "B, no"), ("none", abc, "B, nope"), ("none", abc, "B, no way"), ("none", abc, "B sucks"),
    ("none", abc, "C sounds expensive. Let's talk"), ("none", abc, "Hold on, B worries me"),
    ("none", abc, "Hmm. Let me think about B"), ("none", abc, "I'm not sure, B maybe"),
    # item 3: a lead-in that refuses nothing
    ("letter", abc, "No preference — B"), ("letter", abc, "No strong opinion, B"), ("none", abc, "No, B"),
    ("none", abc, "No, B is wrong"), ("none", abc, "No B"),
    # item 4: the recommendation taken by a verb, and light's "Other — " off before the rules
    ("recommended", abc, "Go with the recommendation"), ("recommended", abc, "go with recommended"),
    ("recommended", abc, "Yes, as recommended"), ("recommended", abc, "Agree with the recommendation"),
    ("recommended", abc, "I agree"), ("recommended", abc, "Follow your recommendation"),
    ("recommended", abc, "Taken in chat (Sam, 2026-11-05 06:00Z): Other — as recommended"),
    ("letter", abc, "Taken in chat (Sam, 2026-11-05 06:00Z): Other — b"), ("recommended", abc, "Other — as recommended"),
    # item 5: lowercase lists and abbreviations
    ("none", abc, "a, b and c are all bad"), ("none", abc, "a, b, c — all bad"), ("none", five, "e.g. a cron job on the node"),
    # item 6 (Reversible: yes, its recommendation): a delegation is the recommendation
    ("recommended", abc, "your call"), ("recommended", abc, "you have the authority to decide."),
    ("recommended", abc, "You decide"), ("recommended", abc, "Use your judgement"), ("none", abc, "your call, but none of these"),
    # the S1: a tap reads its letter only for the whole generated label; a partial label reads none (R10)
    ("none", [("A", "no extra round take"), ("B", "a round")], "Taken in chat (Sam, 2026-11-05 06:00Z): A — no extra round (Recommended)"),
    ("none", [("A", "no extra round take"), ("B", "a round")], "Relayed from skipper-1 (skipper, 2026-11-02): A — no extra round. The check is green."),
    ("letter", [("A", "No — keep it as it is"), ("B", "a round")], "A — No (Recommended)"),
    ("letter", [("A", "none (Recommended)"), ("B", "a round")], "A — none (Recommended)"),
    ("none", [("A", "a road"), ("B", "a round")], "A — no, a cron job"),
    # the real answers' sweep (docs/rabbit-holes-2026-11-02.md S3): shapes the allowlist keeps as picks
    ("none", abc, "B to start, and then we'll configure a yard host"), ("none", abc, 'A ("finish it", in chat)'),
    ("none", abc, "B + open locally, then widened"), ("none", abc, "B+C+add video production"),
    ("none", abc, "C if Orca is installed, B otherwise"), ("none", abc, "C **Applied (D1-C, at the landing).**"),
    ("none", abc, "A (it's skipper, not manager - right?)"),
    # round 1 of the second fix round's review loop: a question, a doubt, a retraction or a refusal after a pick,
    # a combination, a delegation of a detail beside the owner's own option, the owner's own dated chat mention: none
    ("none", node, 'A — would that scale?'),
    ("none", node, 'A: what does it cost?'),
    ("none", node, 'B, or is there something cheaper?'),
    ("none", node, 'C — but why?'),
    ("none", node, 'A, really?'),
    ("none", node, 'C. Not sure.'),
    ("none", node, 'B — maybe'),
    ("none", node, 'B — unsure'),
    ("none", node, "A — I'm not sure"),
    ("none", node, "A — let's talk first"),
    ("none", node, 'A — hold on'),
    ("none", node, 'A, not yet'),
    ("none", node, 'A — absolutely not'),
    ("none", node, "A — I'd rather not"),
    ("none", node, 'A — never'),
    ("none", node, 'B; no'),
    ("none", node, 'A! No.'),
    ("none", node, 'rent a cloud VM sounds expensive'),
    ("none", node, 'keep the cache layer seems risky'),
    ("none", node, 'rent a cloud VM? Is that safe?'),
    ("none", node, 'keep the cache layer? why'),
    ("none", node, 'A and B are fine, but C is better'),
    ("none", node, 'Both A and B add risk; something else'),
    ("none", node, 'go with B — or not'),
    ("none", node, "I'd pick B if it were cheaper, but it isn't"),
    ("none", node, 'Go with B. Actually, scrap that, none.'),
    ("none", node, 'Use A. Hmm, no.'),
    ("none", node, 'B, never'),
    ("none", node, 'B, obviously not'),
    ("none", node, 'Go with B — but honestly it is wrong'),
    ("none", node, 'A and B'),
    ("none", node, 'A + C'),
    ("none", node, 'A/B'),
    ("none", node, 'Is it really up to you?'),
    ("none", node, 'up to you? I want a cron job'),
    ("none", node, 'Use your judgement: a cron job, nothing more'),
    ("none", node, 'Your call — but a cron job would be simpler'),
    ("none", node, 'I trust you on the code, but the design needs a fourth road'),
    ("none", node, "I'd normally say it's your call, but here I want a fourth road"),
    ("none", node, 'whatever you recommend elsewhere, here a cron job'),
    ("none", node, 'your decision last week broke the node; rethink'),
    ("none", node, 'up to you which host, the road is a cron job'),
    ("none", node, "Let's configure it on the rented VM I already have, your call on the size"),
    ("none", node, 'A third road: a cron job. Up to you how to schedule it.'),
    ("none", node, 'Use the rented VM I have. I trust you with the details.'),
    ("none", node, 'As I said, in the chat, 2026-11-01: a cron job on the node'),
    ("letter", node, "A — sounds good"), ("none", abc, "A is fine for now, especially given the rented VM. Have you considered CI?"),
    ("recommended", abc, "Your call."), ("recommended", abc, "up to you"),
    ("none", abc, 'Delegated in chat, 2026-10-29: "get them to do it. you have the authority to decide."'),
    # round 2 of the review loop: the recommendation, delegation and go-ahead roads take the same withdrawal test,
    # a combination on every road, more refusals and doubts after a pick, a go-ahead naming a letter: none
    ("none", abc, 'recommended?'),
    ("none", abc, 'Recommended, no'),
    ("none", abc, 'Recommended — maybe'),
    ("none", abc, 'Recommended. Actually no.'),
    ("none", abc, 'Recommended, but maybe not'),
    ("none", abc, 'as recommended, not yet'),
    ("none", abc, "Recommended — let's talk first"),
    ("none", abc, 'As recommended — wait, what does C do?'),
    ("none", abc, 'Recommended. On second thought, C'),
    ("none", abc, 'As recommended? No.'),
    ("none", abc, 'As recommended. Actually no.'),
    ("none", abc, "Go with the recommendation — wait, let's talk first"),
    ("none", abc, 'Per the recommendation? Maybe'),
    ("none", abc, 'Yes?'),
    ("none", abc, 'OK?'),
    ("none", abc, 'ok?'),
    ("none", abc, 'Go ahead?'),
    ("none", abc, 'LGTM?'),
    ("none", abc, 'Merge?'),
    ("none", abc, 'you decide. No.'),
    ("none", abc, 'B — hell no'),
    ("none", abc, 'B — god no'),
    ("none", abc, 'B — please no'),
    ("none", abc, 'B, I hate it'),
    ("none", abc, 'B: against'),
    ("none", abc, 'B — terrible'),
    ("none", abc, "B, but I'm not convinced"),
    ("none", abc, "B — I don't know"),
    ("none", abc, 'B — TBD'),
    ("none", abc, 'B. TBC'),
    ("none", abc, 'go with B, I hate it'),
    ("none", abc, 'Go with A and B'),
    ("none", abc, "I'd pick A and C"),
    ("none", abc, 'A plus B'),
    ("none", abc, 'A with B'),
    ("none", abc, 'A and also B'),
    ("none", abc, 'use B+C'),
    ("none", abc, 'A — I hate it'),
    ("none", abc, 'A — scratch it'),
    ("none", abc, 'B is fine. Actually, use C instead.'),
    ("none", abc, 'go A'),
    ("none", abc, 'ok A'),
    ("none", abc, 'yes A'),
    ("none", node, "rent a cloud VM, I hate it"), ("none", node, "rent a cloud VM and a cron job on the node"),
    ("none", abc, "Recommended, but skip the docs part"), ("letter", abc, "B — hell yes"),
    # round 3 of the review loop: another letter chosen after the pick, a but-clause or an aside that takes it back,
    # `;` `!` before a refusal, `-` `+` inside a word, a relay or a delegation record of words that refuse or doubt: none
    ("none", abc, "A works, but I'd prefer B"),
    ("none", abc, 'A is fine, but go with B'),
    ("none", abc, 'A is fine, B is better'),
    ("none", abc, 'A is ok, B is best'),
    ("none", abc, "B is fine in theory, but it won't work for us"),
    ("none", abc, "B, but I'd rather not"),
    ("none", abc, 'B, but not really'),
    ("none", abc, "B, though it's a bad idea"),
    ("none", abc, 'B is fine, but it breaks the node'),
    ("none", abc, "I'd go with B, if it weren't for the cost"),
    ("none", abc, 'B, after a design pass'),
    ("none", abc, 'A is the one to drop'),
    ("none", abc, 'A is the one that breaks the node'),
    ("none", abc, 'A is best avoided'),
    ("none", abc, 'B; too complex'),
    ("none", abc, 'B! Too complex'),
    ("none", abc, 'B; overkill'),
    ("none", abc, 'B; bad idea'),
    ("none", abc, 'B-tree index instead of the cache'),
    ("none", abc, 'A-records via the DNS API instead'),
    ("none", abc, 'C++ instead'),
    ("none", abc, 'B-ish'),
    ("none", abc, 'A-ha, I see now: neither'),
    ("none", abc, 'B. I take that back.'),
    ("none", abc, 'B, let me think'),
    ("none", abc, 'B. Or C.'),
    ("none", abc, "B, but I'd rather we didn't"),
    ("none", abc, 'B (no)'),
    ("none", abc, 'B (not really)'),
    ("none", abc, 'B, I disagree'),
    ("none", abc, 'B — though I dislike it'),
    ("none", abc, "I'd take B, but C too"),
    ("none", abc, "A please, though I'm unsure"),
    ("none", abc, "as recommended, but please don't"),
    ("none", abc, 'Sam, in the managing session\'s chat, 2026-11-05: "no"'),
    ("none", abc, 'Sam, in the managing session\'s chat, 2026-11-05: "I hate all three, think again"'),
    ("none", abc, 'Sam, in the managing session\'s chat, 2026-11-05: "maybe B? let\'s talk first"'),
    ("none", abc, 'Delegated in chat, 2026-11-05: "B or C, you decide"'),
    ("none", abc, 'Delegated in chat, 2026-11-05: "your call? hmm"'),
    ("none", abc, 'Recommended and C'),
    ("none", abc, 'as recommended, plus C'),
    ("none", abc, 'the recommendation with B'),
    ("none", abc, "Recommended, but it won't work"),
    ("none", abc, 'Recommended. I take it back.'),
    ("none", abc, 'The recommendation, which ignores the node, so no'),
    ("none", node, "rent a cloud VM, but it breaks the node"), ("letter", abc, "A is the one"),
    ("letter", abc, "A is best."),
    # this build's review loop, round 1 (the S2s its verifier confirmed): a short answer's later sentence, a capital But,
    # a but-clause naming another letter, "actually" before one
    ("none", cv, "B. But it won't work on the node."), ("none", cv, "B! But it breaks the node."),
    ("none", cv, "B, However, it won't work"), ("none", cv, "B. Though it's a bad idea."), ("none", cv, "B. That won't work."),
    ("none", cv, "B. I don't think so."), ("none", cv, "B. Let's not."), ("none", cv, "B. Can't do it."),
    ("none", cv, "B. It's a bad idea."), ("none", cv, "A, but honestly C"), ("none", cv, "B. Actually C."),
    ("none", cv, "B, But it would break the node"), ("none", cv, "B — However it wont work"),
    # …the pronoun "I" and the article "A" name no letter
    ("none", cv, "B, but I'd add a test"), ("none", cv, "B, and I'd like tests too"),
    ("none", cv, "Go with B, and I will review it"), ("none", cv, "B — but I want the tests first"),
    ("none", cv, "as recommended, but I'd add a test"), ("none", cv, "Recommended, and I'd add a test"),
    ("none", cv, 'Delegated in chat, 2026-10-29: "you have the authority to decide. A quick note: keep it small."'),
    ("none", land, "Relayed from f00dcafe (skipper, 2026-11-05): A — land through /finish, but it does not skip the review "
     "(taken by the skipper, f00dcafe: Reversible: yes with a recommendation)"),
    # …a verdict on the pick
    ("none", cv, "B — rejected"), ("none", cv, "B (rejected)"), ("none", cv, "B, rejected"), ("none", cv, "B — veto"),
    ("none", cv, "B — declined"), ("none", cv, "B - denied"), ("none", cv, "B, please do not"), ("none", cv, "B — please don't"),
    ("none", cv, "B (I disagree)"), ("none", cv, "B — talk to me first"), ("none", cv, "B — reconsider"),
    ("none", cv, "B — give me other options"), ("none", cv, "B — dead end"), ("none", cv, "B, but it is broken"),
    # …combinations on every join, the lowercase road's in its own case
    ("none", cv, "A; B"), ("none", cv, "A, also C"), ("none", cv, "A. Also C."), ("none", cv, "A (and C)"),
    ("none", cv, "A - with C"), ("none", cv, "A then B"), ("none", cv, "B but with A's cron"),
    ("none", cv, "Recommended and also C"), ("none", cv, "Recommended, but with C's cron"),
    ("none", cv, "a, and c"), ("none", cv, "a — or c"), ("none", cv, "a — plus c"), ("none", cv, "A With C"),
    # …a pick that echoes its own option's words, a refusal in them included
    ("letter", echoed, "C — neither: a design pass first"), ("letter", echoed, "C, neither: a design pass first"),
    ("none", cv, "A — rent a cloud VM is out; B"),
    # …a condition on the pick stays a pick (round 3 refused each; the owner's real "B, but I don't understand …")
    ("none", cv, "B, but I don't understand why Opus needs so much time. Use it anyway."),
    ("none", cv, "B, but don't touch the docs"), ("none", cv, "B, but not on Fridays"),
    ("none", cv, "B, but no new dependencies"), ("none", cv, "B, if it doesn't slow the check"),
    ("letter", cv, "B is better than A"), ("none", cv, "B is the one we want"), ("letter", cv, "B is best for now"),
    ("none", cv, "B -- simpler"), ("none", cv, "B, with tests, run against main"), ("none", cv, "B): the cron"),
    ("none", cv, "B, since A won't work on the node"),
    ("none", cv, "A, but let's list what B would have deleted, in case we need to reconsider."),
    ("none", cv, 'A — answered by the session as skipper (Reversible: yes; Sam, 2026-10-23: "make it finish, don\'t wait '
     'for me"). Revisit B if it posts more than once a month.'),
    ("none", cv, "Relayed from skipper (manager, 2026-10-21): A — Taken by the skipper on Sam's words: \"run it\". S1 "
     "starts now; S3b and S8 wait for the rebase fix."),
    # round 2 of this build's loop: a but-clause that refuses (its S1), the letter after a joining word, whole shapes
    # after "is the one", a later sentence's verdict about something else, a switch to another letter, a fallback
    ("none", cv, "B, but I don't want it"),
    ("none", cv, "B, but I'm not doing that"),
    ("none", cv, "B, but honestly no"),
    ("none", cv, "B, but I changed my mind"),
    ("none", cv, "B, but it isn't what we need"),
    ("none", cv, "B, but it doesn't scale"),
    ("none", cv, "B, but that won't fly"),
    ("none", cv, "B, but it's the wrong road"),
    ("none", cv, "B, but it would be wrong"),
    ("none", cv, "B, but I'd rather go another way"),
    ("none", cv, "B, though I'm not sold"),
    ("none", cv, "B, but that goes against the brief"),
    ("none", cv, "go with B, but I changed my mind"),
    ("none", cv, "Relayed from skipper (s, 2026-11-05): B, but the owner doesn't want it"),
    ("none", cv, "Recommended, but I don't want it"),
    ("none", cv, "as recommended, but it doesn't scale"),
    ("none", cv, "Go with the recommendation, but that won't fly"),
    ("none", cv, "B, but A seems safer"),
    ("none", cv, "B, or A if it is cheaper"),
    ("none", cv, "B. Or A might be simpler."),
    ("none", cv, "B and A together"),
    ("none", cv, "B with A for the cron"),
    ("none", cv, "B plus A for the backup"),
    ("none", cv, "B, but A should run first"),
    ("none", cv, "B, but A needs to go first"),
    ("none", cv, "Recommended, but A seems safer"),
    ("none", cv, "B is the one we want to avoid"),
    ("none", cv, "B is the one I'd avoid"),
    ("none", cv, "B is the one we should drop"),
    ("none", cv, "B is the one i would not pick"),
    ("none", cv, "B is best for nobody"),
    ("none", cv, "B is better than A, but neither works"),
    ("none", cv, "B is better for the tests than for us; skip it"),
    ("none", cv, "Relayed from skipper (skipper, 2026-11-05): A — land it. Wait for CI first."),
    ("none", cv, "Relayed from skipper (skipper, 2026-11-05): A — land it. Rejected: B, as it repeats the loop."),
    ("none", cv, "Relayed from skipper (skipper, 2026-11-05): A — land it. Not yet merged; the skipper starts /finish."),
    ("none", cv, "Relayed from skipper (skipper, 2026-11-05): A. Reconsider B after S5."),
    ("none", cv, "Relayed from skipper (skipper, 2026-11-05): A, the cap is met. Talk to me if the landing stops."),
    ("none", cv, "B. Reject A."),
    ("none", cv, "B. Rethink the docs later."),
    ("none", cv, "B. Show me more of the logs after."),
    ("none", cv, "B. It's not right to keep A."),
    ("none", cv, "b, a"),
    ("none", cv, "b, a."),
    ("none", cv, "b, a, c"),
    ("none", cv, "B. Sorry, I meant A"),
    ("none", cv, "B... I mean A"),
    ("none", cv, "B. I want A"),
    ("none", cv, "B. But really, I want A"),
    ("none", cv, "B. Switch to A"),
    ("none", cv, "B. Change to A"),
    ("none", cv, "B. Make it A"),
    ("none", cv, "B. A please"),
    ("none", cv, "B. I want C"),
    ("none", cv, "B looks good but C looks better"),
    ("none", cv, "B, but I'd rather do something else entirely"),
    ("none", cv, "Use the rented VM I have; if that fails, use C"),
    ("none", cv, "Something simpler: a webhook. Failing that, take B"),
    ("none", cv, "I'd build a webhook. If you must, pick B"),
    ("none", cv, "I'd take B if you twisted my arm, but none really work"),
    ("letter", cv, "A Approved"),
    ("none", cv, "B seems to be the simplest, just don't bother with macOS banner"),
    ("none", cv, "B — hold. A second reviewer pass would repeat it."),
    ("none", cv, "Delegated in chat, 2026-10-29: \"you have the authority to decide. A quick note: keep it small.\""),
    ("none", cv, "B, but I want the session to open in the scoped window even if it's not targeting the first folder"),
    ("letter", longo, "Rent a cloud VM for the node"), ("letter", longo, "A cron job on the Mac"),
    ("letter", longo, "Hold the step in dispatch until the owner answers again"),
    # round 3 of this build's loop: a later refusal sentence with words after it (its S1), a but-clause without a comma,
    # "let's" only as a go-ahead, the verdict words on every road, more refusals in a but-clause, the owner's own road
    ("none", cv, "B. That won't work for us."),
    ("none", cv, "B. That won't work here."),
    ("none", cv, "B. Let's not do that."),
    ("none", cv, "B. I don't think so, sorry."),
    ("none", cv, "B. It won't scale for us."),
    ("none", cv, "B. That's a bad idea, honestly."),
    ("none", cv, "B. That won't fly with Sam."),
    ("none", cv, "B. Rejected by the team."),
    ("none", cv, "B. Looks fine. Not sure about it though."),
    ("none", cv, "B is fine but I don't want it"),
    ("none", cv, "B looks good but it won't work"),
    ("none", cv, "B sounds good but it doesn't scale"),
    ("none", cv, "B seems right but no"),
    ("none", cv, "A works for me but not really"),
    ("none", cv, "A sounds good but no"),
    ("none", cv, "C is ok but I prefer a fourth road"),
    ("none", cv, "A looks right but I want a different approach"),
    ("none", cv, "A let's do something else instead"),
    ("none", cv, "A let's rethink this"),
    ("none", cv, "A let's drop it"),
    ("none", cv, "B let's skip it"),
    ("none", cv, "C let's revisit later"),
    ("none", cv, "A let's try something different"),
    ("none", cv, "B let's go back to the drawing board"),
    ("none", cv, "Sam, in the managing session's chat, 2026-10-21: \"Rejected.\""),
    ("none", cv, "Sam, in the managing session's chat, 2026-10-21: \"vetoed\""),
    ("none", cv, "Sam, in the managing session's chat, 2026-10-21: \"Denied.\""),
    ("none", cv, "B, but vetoed"),
    ("none", cv, "B, but denied"),
    ("none", cv, "B, but declined"),
    ("none", cv, "B, but that's overkill"),
    ("none", cv, "B, but it's too expensive"),
    ("none", cv, "B, but not at all"),
    ("none", cv, "B, but don't bother"),
    ("none", cv, "B, but I want a different approach"),
    ("none", cv, "B, but I'd prefer something simpler"),
    ("none", cv, "C — I'd go with something else"),
    ("none", cv, "B. Just kidding."),
    ("none", cv, "B. Something else entirely."),
    ("none", cv, "Option B if all else fails; first try a fourth way"),
    ("none", cv, "B — something like it but not it"),
    ("none", cv, "B with a totally different design"),
    ("none", cv, "B, but rethink it"),
    ("none", cv, "B looks good but it won't scale"),
    ("none", cv, "Go with B but skip the docs part"),
    ("none", topic, "name it by `<topic>` alone, as the branch does"),
    # rabbit-holes S6 (D6-B): the closed classifier. Every road accepts only a listed shape; the picks above that now
    # read none (a free tail: "B, but don't touch the docs", "Go with B but skip the docs part") are the closed
    # design's, and keel's README lists the real ones. issue [rabbit-holes-d6b]'s phrases, each as the item reads it:
    # refusals and hedges behind a condition carve-out or after the open lead: none
    ("none", cv, "B, but I want to scrap it"), ("none", cv, "B, but don't actually do it"), ("none", cv, "B. Do not build it."),
    ("none", cv, "B, but not in this form"), ("none", cv, "B — or neither"), ("none", cv, "B, I object"),
    ("none", cv, "B. Redesign."), ("none", cv, "B — redesign it"), ("none", cv, "B. Back to the drawing board."),
    ("none", cv, "B, of course not"), ("none", cv, "B definitely not"), ("none", cv, "B vs C: neither"),
    ("none", cv, "go with B. On reflection no."), ("none", cv, "I'd take B if forced, but I want a new design"),
    ("none", cv, "B with a different twist entirely"), ("none", cv, "B sounds good but is a trap"), ("none", cv, "B (lol no)"),
    ("none", cv, "B please — kidding"), ("none", cv, "B, then scrap it"), ("none", cv, "A it is not"),
    ("none", cv, "recommended and then no"), ("none", cv, "B, and then reconsider"),
    # …the plain picks S3 read as none: picks
    ("letter", cv, "B, though not urgent"), ("letter", cv, "B, but no rush"), ("letter", cv, "B — no new config keys please"),
    # …_withdrawn's later-sentence switch, closed by construction
    ("none", cv, "B. Or don't."), ("none", cv, "B — sorry, I misread, C"),
    # the trap's probe set: more refusals, descriptions, and the feature's own nouns: none
    ("none", cv, "B, no thanks"), ("none", cv, "B? no"), ("none", cv, "B, not now"), ("none", cv, "B, absolutely not"),
    ("none", cv, "B, but later?"), ("none", cv, "B, please?"), ("none", cv, "B for now, then C"), ("none", cv, "B — not yet"),
    ("none", cv, "B — no new config keys, scrap it"), ("none", cv, "B — no new anything, not even B"),
    ("none", cv, "B adds a road"), ("none", cv, "B is what the doc calls the closed lead"), ("none", cv, "B: the closed classifier"),
    ("none", cv, "B would mean a new config key"), ("none", cv, "the recommended pick is B"), ("none", cv, "the pick"),
    ("none", cv, "a pick"), ("none", cv, "letter"), ("none", cv, "recommended pick: none"), ("none", cv, "no pick"),
    ("none", cv, "Picked."), ("none", cv, "Reopened."), ("none", cv, "a design pass"), ("none", cv, "the classifier"),
    ("none", cv, "keel held"), ("none", cv, "B — the pick class"), ("none", cv, "none"), ("none", cv, "Recommended: none"),
    ("none", cv, "B — the skipper should not do it"), ("none", cv, "B — Sam says no"), ("none", cv, "B (the owner disagrees)"),
    ("none", cv, "Relayed from skipper (skipper, 2026-11-09): B, but the owner says no"),
    ("none", cv, "Relayed from skipper (skipper, 2026-11-09): Not yet: B, then A"),
    ("letter", cv, 'Sam, in the managing session\'s chat, 2026-11-09: "B"'),
    ("none", cv, "Note: B"), ("none", cv, "B? Note: it is the simplest"), ("none", cv, "B vs C"), ("none", cv, "B versus C"),
    ("none", cv, "B — Monday, in the morning, 2026-11-10: drop it"),
    ("none", cv, 'Sam, in the managing session\'s chat, 2026-11-09: "no" — so nothing changes'),
    ("none", [(x, "option " + x) for x in "ABCDEFGHI"], "I agree with none of these"),
    ("none", [(x, "option " + x) for x in "ABCDEFGHI"], "I agree"),   # with an option I listed, the go-ahead names a letter: none
    # the closed shapes: picks
    ("letter", cv, "B, please"), ("letter", cv, "B for now"), ("letter", cv, "B — thanks"), ("letter", cv, "A it is"),
    ("letter", cv, "A, not B"), ("letter", cv, "A over B or C"), ("letter", cv, "B is better than A"), ("letter", cv, "go with B"),
    ("letter", cv, "I'd take C"), ("letter", cv, "Let's do B, not C"), ("letter", cv, "B — sounds good, no rush"),
    ("none", cv, "B, but no new dependencies please"), ("letter", cv, "(B)"), ("letter", cv, "**B**."), ("letter", cv, "Option B"),
    ("letter", cv, "B — a cron job on the node"), ("letter", cv, "B — a cron job on the node, for now"),
    ("letter", cv, "a cron job on the node, please"),
    ("none", cv, "B — the build manager (session 3a2e5ff8, 2026-10-22, Reversible: yes)."),
    ("none", cv, 'A (the owner in chat, 2026-11-06: "rounder A").'),
    ("none", cv, 'B — "I\'m ok to add a credit card" (Sam, in chat, 2026-11-04)'),
    ("none", cv, "B — Sam, in the managing session's chat, 2026-10-23: \"Land now, fix helm after\""),
    ("none", cv, "B. Note: keep the old flag for a week."), ("none", cv, "B — N.B. run it on the node first"),
    ("none", cv, "Relayed from skipper (skipper, 2026-11-09): A — land it, though it may need a second round"),
    ("none", cv, "Relayed from skipper (skipper, 2026-11-09): A: land as it is"),
    ("letter", cv, "Relayed from skipper (skipper, 2026-11-09): A, for now"),
    ("recommended", cv, "as recommended, no rush"), ("recommended", cv, "Recommended — thanks"),
    ("recommended", cv, "Go with the recommendation, please"), ("recommended", cv, "your call, thanks"),
    # round 1 of S6's review loop, each confirmed input: none. An attribution is a span the tail is judged past
    ("none", cv, "B — picked by mistake on 2026-11-10, I meant C"), ("none", cv, "B — Hold 2026-11-14 for the review; maybe C"),
    ("none", cv, "A (the owner, 2026-11-10: none of these work)"), ("none", cv, "B (skipper's pick, 2026-11-10). I disagree: none of these."),
    ("none", cv, "B, the owner's pick? Not really; session pending"), ("none", cv, "B (the owner, 2026-11-10) — no, scrap it, none of these"),
    ("none", cv, "B — the owner wants none of these; see the 2026-11-10 note"), ("none", cv, "B — Sam, 2026-11-10: no, redesign"),
    ("none", cv, "B. Rejected, 2026-11-10."), ("none", cv, 'B — "drop it, none of these" — 2026-11-10'),
    ("none", cv, "B — skipper, don't land this; I'll pick again after the 2026-11-12 review"),
    ("none", cv, "B. Talk in the chat first, 2026-11-11."), ("none", cv, "B — landed in the wrong session; redo it"),
    ("none", cv, 'B — "B is a trap" — the reviewer, 2026-11-10'),
    # …a relay, someone else's take, a chat relay and a delegation record judged by the same shapes
    ("none", cv, "Relayed from x (Sam, Session tab (signed), 2026-11-09): B — but don't build it"),
    ("none", cv, "Relayed from x (Sam's form, 2026-11-09): B — wait, actually neither"),
    ("none", cv, "Relayed from skipper (skipper, 2026-11-09): A — the owner says no, none of these"),
    ("none", cv, "Relayed from skipper (skipper, 2026-11-09): A: no wait, redesign"),
    ("none", cv, "Taken in chat (Bob, 2026-11-03): B — I hate it"), ("none", cv, "Taken unattended (Bob's yolo, 2026-11-03): A — but I hate it"),
    ("none", cv, 'Sam, in the managing session\'s chat, 2026-11-09: "none of these, redesign" — applied'),
    ("none", cv, 'Sam, in the managing session\'s chat, 2026-11-09: "no" — done'),
    ("none", cv, 'Sam, in the managing session\'s chat, 2026-11-09, picked "none": nothing'),
    ("none", cv, 'Delegated in chat, 2026-11-08: "your call — don\'t build it"'), ("none", cv, 'Delegated in chat, 2026-11-08: "I trust you, neither of these"'),
    ("none", cv, 'Delegated in chat, 2026-10-29: "your call — actually no, do nothing, I hate all of these"'),
    # …filler alone, a note, a halt, a trailing joiner, a partial echo with a word after it, a letter beside a delegation
    ("none", cv, "is it"), ("none", cv, "so"), ("none", cv, "then"), ("none", cv, "just"), ("none", cv, "now"), ("none", cv, "thanks"),
    ("none", cv, "thank you"), ("none", cv, "that"), ("none", cv, "the branch"), ("none", cv, "all of this"), ("none", cv, "for me"),
    ("none", cv, "B. Note: scrap it, do none of these"), ("none", cv, "B — note-taking aside, neither"),
    ("none", cv, "B — no more building on this"), ("none", cv, "B — no more of this nonsense"), ("none", cv, "B, no more work on this"),
    ("none", cv, "B — no new C"), ("none", cv, "B, but..."), ("none", cv, "B, though."), ("none", cv, "B and"), ("none", cv, "B, also..."),
    ("none", cv, "B, but first"), ("none", cv, "I'd take B, though..."), ("none", cv, "recommended, but..."), ("none", cv, "B so"),
    ("none", [("A", "Keep it as it is"), ("B", "Rewrite the parser in Rust")], "Rewrite the parser in Go"),
    ("none", [("A", "Keep it as it is"), ("B", "Rewrite the parser in Rust")], "B — rewrite the parser in Go"),
    ("none", cv, "Your call, A"), ("none", cv, "up to you A"),
    # the S6 landing review: a refusal after "no new" is no closed noun; a head two options share picks neither; a
    # sentence-initial "A" in a delegation names option A
    ("none", cv, "B — no new changes whatsoever"), ("none", cv, "B, no new code ever"), ("none", cv, "B — no new runs ever"),
    ("none", cv, "B — no new attempts"), ("none", cv, "B — no extra rounds ever"), ("none", cv, "B — no new builds"),
    ("none", cv, "B, no extra effort"), ("none", cv, "B, no new budget"), ("none", cv, "B — no new code please"),
    ("none", cv, "B, no new changes"), ("none", cv, "B, no new commits at all"), ("none", cv, "B — no new builds before review"),
    ("none", cv, "Relayed from skipper (skipper, 2026-11-09): B — no new changes whatsoever"),
    ("none", cv, "B, no new files"), ("none", cv, "B — no extra flags please"),
    ("none", [("A", "run it on the node daily"), ("B", "run it on the node weekly")], "run it on the node"),
    ("letter", [("A", "run it on the node daily"), ("B", "run it on the node weekly")], "run it on the node weekly"),
    ("none", cv, "Your call. A is fine"), ("none", cv, "I trust you. A is fine"), ("none", cv, "Up to you. A is it"),
    ("none", cv, 'Delegated in chat, 2026-11-08: "your call. A is fine"'),
    ("recommended", cv, "Your call"),
    # round 3 of the landing review: "I recommended" takes nothing; a delegation or chat header holds nothing between its
    # words and its date; a chip maps to its option, never the recommendation; "A-OK" is no letter; "no new" names only
    # config keys
    ("none", cv, "I recommended"), ("none", cv, "We recommended, thanks"), ("none", cv, "Yes, I recommended"),
    ("recommended", cv, "I'd go with the recommendation"), ("recommended", cv, "Yes, as recommended"),
    ("none", cv, 'Delegated in chat, not by the owner, 2026-11-09: "your call"'),
    ("none", cv, 'Delegated in chat, never, 2026-11-09: "your call"'),
    ("none", cv, 'Delegated in chat (none of these, so no), 2026-11-09: "your call"'),
    ("none", cv, 'Delegated in chat? no, 2026-11-09: "your call"'),
    ("none", cv, 'Delegated in chat, but he said wait, 2026-11-09: "your call"'),
    ("recommended", cv, 'Delegated in chat, 2026-11-09 10:00: "your call"'),
    ("none", cv, 'Sam, in the withdrawn not this chat, 2026-11-09: "B"'),
    ("letter", cv, 'Sam, in the managing session\'s chat, 2026-11-09: "B"'),
    ("letter", [("A", "Land now — fix before arming"), ("B", "Hold — fix first")], 'Sam, in the managing session\'s chat, 2026-10-22, picked "Land now":'),
    ("letter", [("A", "Land now — fix before arming"), ("B", "Hold — fix first")], 'Sam, in the managing session\'s chat, 2026-10-22, picked "B":'),
    ("none", [("A", "Land now — fix before arming"), ("B", "Hold — fix first")], 'Sam, in the managing session\'s chat, 2026-10-22, picked "go":'),
    ("none", cv, "A-OK"), ("none", cv, "A-fine"), ("letter", cv, "A - OK"), ("letter", cv, "A, ok"),
    # round 2 of the landing review: keel held's own advice ("B, confirmed") picks; "launch" opens no go-ahead, as on
    # main; "no new <noun>" refuses an option that adds that noun
    ("letter", cv, "B, confirmed"), ("letter", cv, "B (confirmed)"), ("none", cv, "launch"), ("none", cv, "launch it"),
    ("none", [("A", "add a config key for it"), ("B", "add a new file per module")], "A — no new config keys please"), ("none", [("A", "add a config key for it"), ("B", "add a new file per module")], "I'd take A, no new keys"),
    ("none", [("A", "add a config key for it"), ("B", "add a new file per module")], "go with B, no new files"), ("none", [("A", "add a config key for it"), ("B", "add a new file per module")], "B — no new files please"),
    ("none", [("A", "add a config key for it"), ("B", "add a new file per module")], "add a config key for it, no new config keys"),
    ("letter", [("A", "add a config key for it"), ("B", "add a new file per module")], "B — no new config keys"), ("none", [("A", "add a config key for it"), ("B", "add a new file per module")], "A, no new files"),
    ("none", [("A", "x"), ("B", "y (Recommended)"), ("C", "z")], "As recommended, not B"),
    ("none", [("A", "x"), ("B", "y (Recommended)"), ("C", "z")], "Recommended, rather than B"),
    ("recommended", [("A", "x"), ("B", "y (Recommended)"), ("C", "z")], "As recommended, not C"),
    ("recommended", [("A", "Run it on the Mac"), ("B", "a cron job on the node (Recommended)")],
     "Taken unattended (Sam's yolo, 2026-11-03): A cron job on the node"),
    ("letter", [("A", "Run it on the Mac"), ("B", "a cron job on the node (Recommended)")],
     "Taken unattended (Sam's yolo, 2026-11-03): B — a cron job on the node"),
    # …and the shapes the fixes keep: picks
    ("letter", cv, "Relayed from skipper (skipper, 2026-11-09): A"), ("letter", cv, "Relayed from skipper (skipper, 2026-11-09): A — land it"),
    ("none", cv, "Relayed from skipper (skipper, 2026-11-09): A — the skipper (session 07f82117, 2026-11-07; Reversible: yes)."),
    ("none", cv, "B — the manager, 2026-10-28 (Reversible: yes)"), ("none", cv, "B — taken by the skipper (07f82117, 2026-11-07 22:25 PST)"),
    ("none", cv, "A (the owner, in chat, 2026-11-04)"), ("none", cv, "B — Sam in chat, 2026-10-05."),
    ("letter", cv, 'Sam, in the managing session\'s chat, 2026-11-09: "go with B" — applied'),
    ("recommended", cv, 'Delegated in chat, 2026-11-08: "your call, go ahead"'), ("recommended", cv, "yes"), ("recommended", cv, "ok, go"),
    ("letter", cv, "Rent a cloud VM"), ("letter", cv, "rent a cloud VM, please"),
    # round 2 of S6's review loop, each confirmed input: none. The attribution road and the bold reply run are gone
    ("none", cv, "B — Neither in chat, 2026-11-04"), ("none", cv, "B — None in a chat, 2026-11-04"),
    ("none", cv, "B, the owner, 2026-11-04 (no wait, scrap B, 2026-11-04)"),
    ("none", cv, "B — the skipper's pick (Reversible: yes; actually the owner said none of these)"),
    ("none", cv, "B — the owner (2026-11-04; picked by mistake, I meant C)"), ("none", cv, "B — the owner, 2026-11-04 10:00 nope"),
    ("none", cv, "B — the skipper (session 3a2e5ff8: the owner refused it, redesign)"),
    ("none", [("A", "split and redo"), ("B", "continue"), ("C", "land as is")], "C — the owner (in chat, 2026-11-10: not before the split)"),
    # …a go-ahead opens with a go word, and asks nothing
    ("none", cv, "is it ok now"), ("none", cv, "do I merge"), ("none", cv, "is that a go"), ("none", cv, "do you approve"),
    ("none", cv, "the build is fine"), ("none", cv, "this build"), ("none", cv, "the build"), ("none", cv, "great"), ("none", cv, "+1?"),
    ("none", cv, "is it fine"), ("none", cv, "is that good"), ("none", cv, "so is this ok"), ("none", cv, "thanks, is that fine"),
    ("none", cv, "B, is it ok"), ("recommended", cv, "+1!"), ("recommended", cv, "go ahead"), ("recommended", cv, "Recommended, go ahead"),
    ("letter", cv, "B, go ahead"), ("letter", cv, "B — go for it"),
    # …a chat relay and a delegation record: the owner's name, the quote, a closed note at most
    ("none", cv, 'Sam, in the managing session\'s chat, 2026-11-04: "B" — then withdrew it: neither'),
    ("none", cv, 'Sam, in the chat, 2026-11-04 (he said "B" and then "no"): not this'),
    ("none", cv, 'Delegated in chat, 2026-11-04: "your call" — withdrawn the next day: wait for the redesign'),
    ("none", cv, 'Not Sam, in the chat, 2026-11-04: "B"'),
    ("none", cv, 'Sam, in the managing session\'s chat, 2026-10-28, picked "B": "no wait, none of these"'),
    ("none", [("A", "split and redo"), ("B", "continue"), ("C", "land as is")], 'Sam, in the managing session\'s chat, 2026-11-04: "C" — an hour later: "no, split it"'),
    ("letter", cv, 'Sam, in the managing session\'s chat, 2026-10-28, picked "B":'), ("letter", cv, 'Sam, in the chat, 2026-11-04: "B" — done'),
    # …a builder's bold reply run into the box picks nothing
    ("none", cv, "B **Picked.** no, actually none"), ("none", cv, "C **Applied (D1-C).** no wait, I meant A"), ("none", cv, "C **Done.**"),
    # keel-sentence-pick (D2-A): the stated pick, the last road. The owner's reports of 2026-11-09 and 2026-11-19 read as B, in the
    # two whole shapes, one letter, the pick the last sentence, the statements before it bounded; then the none cases, one per leak
    # a review round found
    ("letter", abc, "the keel is broken. The choice is B."), ("letter", abc, "The choice is B."), ("letter", abc, "B is the choice."), ("letter", abc, "the keel is broken. B is the choice"), ("letter", abc, "my pick: B"), ("letter", abc, "My pick: C, please."), ("letter", abc, "The keel is slow. The choice is B, for now."), ("letter", abc, "The decision is **B**."), ("letter", abc, "So, my answer is option C"), ("letter", abc, "The keel is broken.\n\nB is the choice."), ("letter", abc, "Details are in the doc.\n\nThe choice is C."), ("letter", abc, "A is the choice."), ("letter", abc, "The choice is B, no rush."), ("letter", abc, "**The choice is B.**"), ("letter", abc, "Option A is my pick."), ("letter", abc, "Relayed from skipper (manager, 2026-11-20): the choice is B"),
    ("none", abc, "The choice is B or A."),
    ("none", abc, "The choice is B and C."),
    ("none", abc, "A. The choice is B."),
    ("none", abc, "B was one road. The choice is B."),
    ("letter", abc, "The choice is B, but later."),
    ("none", abc, "The choice is B. Rejected by the team."),
    ("none", abc, "The choice is not B."),
    ("none", abc, "Not B. The choice is C."),
    ("none", abc, "The choice is B, I think."),
    ("none", abc, "I think the choice is B."),
    ("none", abc, "The choice would be B."),
    ("none", abc, "The choice might be B."),
    ("none", abc, "The choice is B?"),
    ("none", abc, "Is the choice B? The choice is B."),
    ("none", abc, "He said \"the choice is B\"."),
    ("none", abc, "Scrap that. The choice is B."),
    ("none", abc, "Wrong, the choice is B."),
    ("none", abc, "The choice is A quick one."),
    ("none", abc, "The choice is B and the build is slow."),
    ("none", abc, "The choice is B. C is wrong."),
    ("none", abc, "The choice is D."),
    ("none", abc, "Overkill. B."),
    ("none", abc, "the keel is broken. B."),
    ("none", abc, "Rejected by the team. C."),
    ("none", abc, "The choice is B. The choice is C."),
    ("none", abc, "The a is b. The c is d. The e is f. The g is h. The choice is B."),
    ("none", abc, "word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word word. The choice is B."),
    ("none", abc, "Dont build it yet. The choice is B."),
    ("none", abc, "Park it. The choice is B."),
    ("none", abc, "Shelve it. The choice is B."),
    ("none", abc, "Defer the build. The choice is B."),
    ("none", abc, "Postpone it. The choice is B."),
    ("none", abc, "Halt. The choice is B."),
    ("none", abc, "Freeze the branch. The choice is B."),
    ("none", abc, "Cant decide. The choice is B."),
    ("none", abc, "Yet to decide. The choice is B."),
    ("none", abc, "Still deciding. The choice is B."),
    ("none", abc, "TBD. The choice is B."),
    ("none", abc, "Pending Sam's review. The choice is B."),
    ("none", abc, "Draft answer. The choice is B."),
    ("none", abc, "Suppose we had twice the budget. The choice is B."),
    ("none", abc, "Assuming the budget holds. The choice is B."),
    ("none", abc, "As long as it stays cheap. The choice is B."),
    ("none", abc, "Provided it stays cheap. My pick: B."),
    ("none", abc, "Hypothetically. The choice is B."),
    ("none", abc, "Imagine we had a team. The choice is B."),
    ("none", abc, "Say we had more time. The choice is B."),
    ("none", abc, "Possibly. The choice is B."),
    ("none", abc, "Dunno. The choice is B."),
    ("none", abc, "Nah. The choice is B."),
    ("none", abc, "Slow today. The choice is B."),
    ("none", abc, "A quick note. The choice is B."),
    ("none", abc, "A is fine. B is the choice."),
    ("none", abc, "A sounds good. The choice is B."),
    ("none", abc, "A please. The choice is B."),
    ("none", abc, "A it is. The choice is B."),
    ("none", abc, "A seems best. The choice is B."),
    ("none", abc, "A is better. The choice is B."),
    ("none", abc, "Which one is the riskiest. The answer is C."),
    ("none", abc, "What breaks first. B is the answer."),
    ("none", abc, "Who wins on cost. The answer is A."),
    ("none", abc, "Rewrite the parser in Go. The choice is B."),
    ("none", abc, "Place it on the other Mac. My pick: A."),
    ("none", abc, "Add a config key for the timeout. The choice is B."),
    ("none", abc, "Go with c. The choice is B."),
    ("none", abc, "c is cheaper. The choice is B."),
    ("none", abc, "I prefer option-C. The choice is B."),
    ("none", abc, "A third way is best. The choice is B."),
    ("none", abc, "Something cheap would do, e.g.\nB."),
    ("none", abc, "It should be Dr.\nC."),
    ("none", abc, "Details are in App. B."),
    ("none", abc, "Read it in Pt. B."),
    ("none", abc, "Rev. B."),
    ("none", abc, "Look at pg. B."),
    ("none", abc, "See fig. B is the choice."),
    ("none", abc, "Ask Dr. C is the choice."),
    ("none", abc, "Rev. B is the choice."),
    ("none", abc, "Details are in App.\nB is the choice."),
    ("none", abc, "See Exh. B is the choice."),
    ("none", abc, "See Ref. B is the choice."),
    ("none", abc, "Per Art. B is the choice."),
    ("none", abc, "See vol. B is the choice."),
    ("none", abc, "See Annex. B is the choice."),
    ("none", abc, "Talk to Sr. B is the choice."),
    ("none", abc, "Ask Dr.\n\nB is the choice."),
    ("none", abc, "Everything is paused. The choice is B."),
    ("none", abc, "The build is stopped. The choice is B."),
    ("none", abc, "The work is halted. The choice is B."),
    ("none", abc, "The branch is held. The choice is B."),
    ("none", abc, "The plan is cancelled. The choice is B."),
    ("none", abc, "Everything is reverted. The choice is B."),
    ("none", abc, "This idea was scrapped. The choice is B."),
    ("none", abc, "The previous answer is dropped. The choice is B."),
    ("none", abc, "The plan is skipped. The choice is B."),
    ("none", abc, "The fix is blocked. The choice is B."),
    ("none", abc, "The build is abandoned. The choice is B."),
    ("none", abc, "The old pick is void. The choice is B."),
    ("none", abc, "This was mistaken. The choice is B."),
    ("none", abc, "The idea is bad. The choice is B."),
    ("none", abc, "Rewrite the parser in Go. I think it is slow. The choice is B."),
    ("none", abc, "Place it on the other Mac. I see the keel is slow. My pick: A."),
    ("none", abc, "Run it in CI. I think it is safe. The choice is B."),
    ("none", abc, "Keep things as they are. The choice is B."),
    ("none", abc, "Leave it as is. The choice is B."),
    ("none", abc, "a is better. The choice is B."),
    ("none", abc, "The other two are better. The choice is B."),
    ("none", abc, "The first one is better. The choice is B."),
    ("none", abc, "Recommended is fine. The choice is B."),
    ("none", abc, "Some answers are misread, e.g. the choice is B."),
    ("none", abc, "Some shapes are missing, e.g. my pick: B."),
    ("none", abc, "Is it the riskiest. The answer is C."),
    ("none", abc, "Are we sure about this. The choice is B."),
    ("none", abc, "This is provisional. The choice is B."),
    ("none", abc, "It is doubtful. The choice is B."),
    ("none", abc, "Nobody is convinced. The choice is B."),
    ("none", [("A", "Postgres"), ("B", "SQLite"), ("C", "neither")], "Postgres is better. The choice is B."),
    ("none", [("A", "merge"), ("B", "split"), ("C", "wait")], "Merge is better. The choice is B."),
    ("none", abc, "The keel is broken. The choice is B, not C."), ("none", abc, "The keel is broken. The answer is B, not C."),
    ("letter", abc, "This keel seems broken. B is the choice."), ("letter", abc, "The keel is broken. My answer is C."),
    # D3-A's fresh review: a halt or withdrawal in the front is no permission; single quotes are quotations too
    ("none", abc, "The plan is on ice. The choice is B."),
    ("none", abc, "The plan is on standby. The choice is B."),
    ("none", abc, "The plan is unapproved. The choice is B."),
    ("none", abc, "The plan is rescinded. The choice is B."),
    ("none", abc, "The plan is stalled. The choice is B."),
    ("none", abc, "The text is 'the keel is broken'. The choice is B."),
    ("none", abc, "The text is ’the keel is broken’. The choice is B."),
    ("none", abc, "The text is `the keel is broken`. The choice is B."),
    ("letter", abc, "The parser's output is broken. The choice is B."),
    ("letter", abc, "The parser’s output is broken. The choice is B."),
    ("letter", abc, "The users' parser is broken. The choice is B."),
    ("letter", abc, "The users’ parser is broken. The choice is B."),
    ("none", abc, "c’s cost is lower. The choice is B."),
    ("none", abc, "c's cost is lower. The choice is B."),
    ("none", abc, "The C-based approach is cheaper. The choice is B."),
    ("none", abc, "The b-based approach is cheaper. The choice is B."),
    ("none", abc + [("I", "last road")], "i is better. The choice is B."),
    ("none", abc, "a IS better. The choice is B."),
    ("none", [("A", "yes"), ("B", "no")], "Yes is better. The choice is B."),
    ("none", [("A", "Go"), ("B", "Rust")], "Go is better. The choice is B."),
    # Confirmed S2 findings: discourse before questions, withdrawals, and option subjects mistaken for prose.
    ("none", abc, "So is it safe. The choice is B."),
    ("none", abc, "Then are we agreed. The choice is B."),
    ("none", abc, "Is it safe. The choice is B."),
    ("letter", abc, "So the keel is broken. The choice is B."),
    ("letter", abc, "Then the keel is broken. The choice is B."),
    ("none", abc, "The plan is revoked. The choice is B."),
    ("none", abc, "The plan is awaiting approval. The choice is B."),
    ("none", abc, "a costs less and is faster. The choice is B."),
    ("none", abc, "a has lower cost and is simpler. The choice is B."),
    ("letter", abc, "a simple tool is enough. The choice is B."),
    ("letter", abc, "a lower cost is useful. The choice is B."),
    ("none", nine, "I looks good. The choice is B."),
    ("letter", nine, "I think the keel is broken. The choice is B."),
    ("letter", nine, "I was testing the keel. The choice is B."),
    ("letter", nine, "I feel the keel is broken. The choice is B."),
    # Confirmed S2 findings: discourse before a question still asks; option A's predicates are not articles.
    ("letter", abc, "OK, the keel is broken. The choice is B."),
    ("letter", abc, "Well, the keel is broken. The choice is B."),
    ("none", abc, "a runs faster and is cheaper. The choice is B."),
    ("none", abc, "a takes less space and is simpler. The choice is B."),
    ("letter", abc, "a run is cheaper. The choice is B."),
    ("letter", abc, "a smaller tool takes less space and is simpler. The choice is B."),
    ("none", nine, "I is the choice, not B."),
    ("none", nine, "Option I is my pick, not C."),
    ("letter", abc, "The keel is slow. The parser is old. The output is broken. The choice is B."),
    ("none", abc, "The keel is slow. The parser is old. The output is broken. The page is empty. The choice is B."),
    # Confirmed S2 findings: further question openings, refusal words, halt inflections and option-A predicates.
    ("none", abc, "Am I right that it is safe. The choice is B."),
    ("none", abc, "Please, is it safe. The choice is B."),
    ("none", abc, "To confirm, is it safe. The choice is B."),
    ("none", abc, "May we say it is safe. The choice is B."),
    ("none", abc, "The plan is declined. The choice is B."),
    ("none", abc, "The plan is unacceptable. The choice is B."),
    ("none", abc, "a uses less memory and is simpler. The choice is B."),
    ("none", abc, "a will run faster and is cheaper. The choice is B."),
    ("none", abc, "The plan is pausing. The choice is B."),
    ("none", abc, "The plan is shelving. The choice is B."),
    ("none", abc, "The plan is postponing. The choice is B."),
    ("letter", abc, "a small tool uses less memory and is simpler. The choice is B."),
    ("letter", abc, "a small tool will run faster and is cheaper. The choice is B."),
    ("letter", abc, "To confirm, the keel is broken. The choice is B."),
    # Confirmed S2 findings: repeated discourse prefixes, stop phrases, and lowercase option-A constructions.
    ("none", abc, "Thanks, is it safe. The choice is B."),
    ("none", abc, "Also, is it safe. The choice is B."),
    ("none", abc, "Just to check, is it safe. The choice is B."),
    ("none", abc, "Thanks, also, is it safe. The choice is B."),
    ("none", abc, "Also, just to check, is it safe. The choice is B."),
    ("none", abc, "The plan is overruled. The choice is B."),
    ("none", abc, "The plan is ditched. The choice is B."),
    ("none", abc, "The plan is uncertain. The choice is B."),
    ("none", abc, "The plan is unconfirmed. The choice is B."),
    ("none", abc, "We prefer a because it is cheaper. The choice is B."),
    ("none", abc, "a delivers better performance and is cheaper. The choice is B."),
    ("none", abc, "a works well and is cheaper. The choice is B."),
    ("none", abc, "The plan is on the back burner. The choice is B."),
    ("none", abc, "The plan is at a standstill. The choice is B."),
    ("letter", abc, "Thanks, the keel is broken. The choice is B."),
    ("letter", abc, "Also, the keel is broken. The choice is B."),
    ("letter", abc, "Just to check, the keel is broken. The choice is B."),
    ("letter", abc, "We prefer a small tool because it is cheaper. The choice is B."),
    ("letter", abc, "a small tool delivers better performance and is cheaper. The choice is B."),
    ("letter", abc, "a small tool works well and is cheaper. The choice is B."),
]
# Parse real option lines: a recommendation marker must not hide the option's own name in the front.
for tag in ("", k.RECOMMENDED_TAG):
    _, parsed, _ = k.parse("# Storage\n\n- **D1 — storage**\n  - A — Postgres%s\n  - B — SQLite\n"
                           "  - C — neither\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n" % tag)
    opts = parsed[0]["options"]
    if tag:
        assert tag.strip() in opts[0][1], opts
    cases.append(("none", opts, "Postgres is better. The choice is B."))
    cases.append(("letter", opts, "the keel is broken. The choice is B."))
for prefix in ("OK,", "Okay,", "Well,", "Well, OK,"):
    for question in ("is it safe", "are we agreed"):
        cases.append(("none", abc, "%s %s. The choice is B." % (prefix, question)))
# The reverse shape captures I as an option, although the general reference reader treats "I is" as a pronoun.
stated_i = ("I is the choice.", "Option I is my pick.", "Option I is the choice.", "The choice is I.",
            "The keel is broken. Option I is my pick.")
cases.extend(("letter", nine, answer) for answer in stated_i)
print("stated option I:", all(k.pick_of(answer, nine) == ("letter", "I") for answer in stated_i))
# The same front policy applies to synonyms and contractions, including a condition expressed as a statement.
for phrase in ("denied", "vetoed", "disallowed", "forbidden", "disapproved", "off", "conditional",
               "contingent on approval", "subject to review", "dependent on approval"):
    cases.append(("none", abc, "The plan is %s. The choice is B." % phrase))
for contraction in ("wasnt", "werent", "havent", "hasnt", "hadnt", "mustnt", "neednt", "shant"):
    cases.append(("none", abc, "This is something we %s approved. The choice is B." % contraction))
# D1's listed abbreviations join across a single wrapped line; only a blank line overrides them. Exercise a
# whole stated pick after each, since the bare-letter road's absence can hide a splitter that cut a reference.
for abbrev in ("rev", "pt", "pg", "app", "para", "sect", "ex", "co", "inc"):
    for name in (abbrev, abbrev.upper(), abbrev.title()):
        for gap in (" ", "\n", "\r\n", "\t", "\n  \n"):
            want = "letter" if gap == "\n  \n" else "none"
            for pick in ("B is the choice.", "The choice is B."):
                cases.append((want, abc, "Details are in %s.%s%s" % (name, gap, pick)))
# The fresh loop's round 1 (2026-11-21), each confirmed false pick a case: stop-list siblings, a front that sets up the
# question "The answer is B" answers, positions and numbers, open verbs after a lone a or I, lead-ins and tags of a
# question, an instruction joined across an abbreviation, a line or a relative clause, emphasis and hyphen around a
# letter, and another option's label.
for front in ("This is just a test.", "This is an example.", "This is preliminary.", "The plan is under review.",
              "The plan is in limbo.", "The plan is killed.", "The plan is axed.", "The plan is terminated.",
              "It is fine so long as it stays cheap.", "It is fine whenever the budget is approved.", "It is up to Sam.",
              "This is Sam's call.", "It is Sam's decision.", "The build is aborted.", "The plan is invalid.",
              "The plan is nixed.", "The plan is incorrect.", "The plan is moot.", "The plan is superseded.",
              "The plan is reversed.", "The plan is rolled back.", "The plan is set aside.", "The plan is a non-starter.",
              "The plan is up in the air.", "Had we known it was slow.", "This is a joke.", "This is a placeholder.",
              "The last one is better.", "The middle one is best.", "Option 1 is better.", "Option 3 is cheaper.",
              "Option three is cheaper.", "The 1st one is better.", "The suggested one is fine.", "a wins and is cheaper.",
              "a beats the rest and is cheaper.", "a can run faster and is cheaper.", "Now, is it safe.",
              "Honestly, is it safe.", "Quick check, is it safe.", "It is safe, right.", "It is safe, correct.",
              "Rewrite it as a web app. The keel is broken.", "Move it all into the app. The parser is slow.",
              "Pay the ex. The keel is broken.", "Rewrite the parser in Go\nThe keel is broken.",
              "- rewrite the parser in Go\n- the keel is broken.\n", "_C_ is cheaper.", "__C__ is cheaper.", "_c_ is cheaper.",
              "The plan-C road is cheaper.", "Delete the branch that is stale.", "Rewrite the parser that is slow.",
              "Ship whatever is ready."):
    cases.append(("none", abc, front + ("" if front.endswith("\n") else " ") + "The choice is B."))
for answer in ("One of these options is broken. B is the one.", "The culprit is clear. The answer is B.",
               "The risky choice is obvious. B is the choice."):
    cases.append(("none", abc, answer))
cases.append(("none", [("G", "road G"), ("H", "road H"), ("I", "road I")], "I wins and is cheaper. The choice is H."))
# The build loop's round 1 (2026-11-24): halt, trial, condition and hedge siblings, and the rules no case could fail.
for front in ("We are waiting on legal.", "This is tabled.", "This item is out of scope.", "Everything here is deprioritised.",
              "This is a dry run.", "This is a trial.", "This is up for debate.", "Depending on the cost, this is fine.",
              "It is fine in theory.", "I hope it is safe.", "It is far from ready.", "The call is Sam's.",
              "It is for Sam to settle.", "It is fine barring surprises.", "The build is deprecated."):
    cases.append(("none", abc, front + " The choice is B."))
for answer in ("The keel is broken. The answer is B.", "The keel is broken. B is the one.",
               "The details are in Fig. B is the choice.", "The 2nd road is cheaper. The choice is B.",
               " ".join(["The keel is broken."] * 3) + " " + " ".join(["it is"] * 30) + ". The choice is B."):
    cases.append(("none", abc, answer))
cases.append(("letter", abc, "The keel is broken. The plan is sound. The choice is B."))
pg_opts = [("A", "Postgres — a managed server"), ("B", "SQLite — a file beside the app"), ("C", "neither")]
cases.append(("none", pg_opts, "Postgres is better. The choice is B."))
cases.append(("letter", pg_opts, "the keel is broken. The choice is B."))
for answer in ("The answer is B.", "B is the one.", "The keel is\nbroken. The choice is B."):
    cases.append(("letter", abc, answer))
for want, opts, answer in cases:
    got = k.pick_of(answer, opts)[0]
    print("%s %s %s" % ("ok  " if got == want else "FAIL", want, answer[:60]))
# the second fix round's S1: every fixture option tapped in a light questionnaire, written as light_write writes it
taps = bad = 0
for _, opts, _ in cases:
    for l, lab, _ in (k.light_options({"options": opts, "recommended": opts[0][0]}) if opts else []):
        got = k.pick_of(k.CHAT_ANSWER % ("2026-11-05 06:00Z", "%s — %s" % (l, lab)), opts)
        taps, bad = taps + 1, bad + (got != ("letter", l))
        if got != ("letter", l):
            print("FAIL tap %s — %s read %s" % (l, lab, got))
print("taps misread: %d of %d" % (bad, taps))
print("letter of a chat quote:", k.pick_of('Sam, in the managing session\'s chat, 2026-11-09: "B, please" — applied', abc))
print("letter of go with B:", k.pick_of("go with B, but later", ab)[1])
print("letter of A over B:", k.pick_of("A over B", abc)[1], k.pick_of("Prefer A over C", abc)[1], k.pick_of("b", abc)[1],
      k.pick_of("B is out; go with A", abc)[1])
# #504's review round: an answer that is one option's whole text picks it; a dash run after a letter stays fast
print("whole option text:", k.pick_of("merge", [("A", "merge"), ("B", "keep them separate")]),
      k.pick_of("No.", [("A", "yes"), ("B", "no")]))
import time
t0 = time.time(); k.pick_of("B. " + "-" * 60, ab); print("dash run fast:", time.time() - t0 < 0.5)
# The build loop's round 1: the yes/no test's lead-ins are atomic; "so ok, " ×26 backtracked for hours before.
t0 = time.process_time(); r = k.pick_of("so ok, " * 26 + "the keel is broken. The choice is B.", abc)
print("lead-in run fast:", time.process_time() - t0 < 0.5, r)
# A fourfold input increase stays below an eightfold CPU increase (plus timer noise). The old splitter
# retried at every period: 2,000 to 8,000 periods took roughly sixteen times as long. CPU time avoids load waits.
punct_times, punct_none = [], True
for n in (2000, 8000):
    t0 = time.process_time()
    for _ in range(3):
        punct_none = k.pick_of("text " + "." * n + "end", ab) == ("none", None) and punct_none
    punct_times.append((time.process_time() - t0) / 3)
print("punctuation runs scale:", punct_none and punct_times[1] <= 8 * punct_times[0] + 0.01)
# Spaced periods used to copy the remaining answer at every boundary before rejecting the sentence count.
spaced_times, spaced_none = [], True
for n in (16000, 64000, 256000):
    answer = "text " + ". " * n + "end"
    t0 = time.process_time()
    for _ in range(3):
        spaced_none = k.pick_of(answer, ab) == ("none", None) and spaced_none
    spaced_times.append((time.process_time() - t0) / 3)
print("spaced punctuation scales:", spaced_none and all(b <= 8 * a + 0.01 for a, b in zip(spaced_times, spaced_times[1:])))
print("spaced punctuation bounded:", len(k._sentences(". " * 100, [l for l, _ in ab])) == 5)
mg, yn = [("A", "merge"), ("B", "keep them separate")], [("A", "yes"), ("B", "no")]
print("a question of an option's words:", k.pick_of("Merge?", mg), k.pick_of("Yes?", yn), k.pick_of("another road?", ab))
print("a conjunction kept before a refusal:", k.pick_of("recommended and no", ab), k.pick_of("recommended then reconsider", ab),
      k.pick_of("recommended but misses the point", ab), k.pick_of("Recommended, and no", ab), k.pick_of("recommended then ship it", ab))
print("go words around an option's text:", k.pick_of("yes, merge", mg), k.pick_of("ok merge", mg), k.pick_of("yes", mg))
print("a negated keel step by its path:", k.brief_steps("Do not run `python3 ./x/modules/keel/bin/keel step docs/x.md S1 done` yet"),
      k.brief_steps("Never run bin/keel step docs/x.md S1"), k.brief_steps("then run `python3 ./x/bin/keel step docs/x.md S1 done`"))
print("but without a comma:", k.pick_of("recommended but overkill", ab), k.pick_of("recommended but too expensive", ab),
      k.pick_of("recommended with tests", ab))
PY
KEEL="$B/keel" python3 "$T/classes.py" > "$T/classes.out" 2>&1
check "$(grep -c "^ok  " "$T/classes.out")" "1356" "every classifier case as the hand-check and the review rounds read it"
lacks "$T/classes.out" "FAIL" "…none misread"
grep '^FAIL' "$T/classes.out" | sed 's/^/         | /'
has "$T/classes.out" "taps misread: 0 of" "every fixture option, tapped in chat as light_write writes it, reads as its own letter (the S1)"
has "$T/classes.out" "punctuation runs scale: True" "punctuation runs without whitespace are none and scale below quadratic time"
has "$T/classes.out" "spaced punctuation scales: True" "spaced punctuation stays none and scales below quadratic time"
has "$T/classes.out" "spaced punctuation bounded: True" "sentence splitting stops when the four-sentence limit is exceeded"
has "$T/classes.out" "stated option I: True" "both stated-pick forms select exactly option I, including after a front"
has "$T/classes.out" "letter of a chat quote: ('letter', 'B')" "a chat relay picks what its quote picks (S6)"
has "$T/classes.out" "letter of go with B: B" "a letter in the first words is the pick"
has "$T/classes.out" "letter of A over B: A A B None" "the letter picked, never the one refused beside it; a lowercase letter upper-cased; a choice verb after a refusal no pick (S6)"

echo "the owner's letter and a condition (keel-letter-condition): a judged line in git, failing closed"
# The corpus is bench/letter-conditions.jsonl (the pulled matcher's ~70 probes, the owner's real conditions and the
# refusals its review rounds found). The gate is a stand-in that answers each answer as the corpus intends: these cases
# prove the closed shape, the judged line, the roads and the fail-closed paths, never the model (`keel conditions bench`
# does, and spends). keel_config's table holds the row off, so no case here reaches a live gate
cat > "$T/conditions.py" <<'PY'
import json, os, subprocess, sys, time
from importlib.machinery import SourceFileLoader
sys.argv = ["keel"]
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
c = k._conditions()
T = os.environ["T"]
abc = [("A", "one road"), ("B", "another road"), ("C", "a third way")]
L = [x for x, _ in abc]
rows = [json.loads(l) for l in open(os.environ["CORPUS"]) if l.strip()]
for r in rows:
    r["answer"] = r["answer"].replace("{owner}", k.OWNER)
WANT = {}
for r in rows:
    w = k.condition_words(r["answer"])
    hit = c.shape(k, w, L) if w is not None else None
    if hit:
        WANT[hit[1]] = r["intended"]
def say(ok, what):
    print(("ok   " if ok else "FAIL ") + what)

class Gate:
    """keel.letter-condition's stand-in: `oracle` answers as the corpus intends; `fixed` gives each question its p;
    `raise` fails with `err`; `off` is an off row (resolve None). `model` is the row's, `answered` the reply's."""
    def __init__(self, mode="oracle", p=None, empty=False, err="vendor down", model="jev-1.14.0", answered=None):
        self.mode, self.p, self.empty, self.err, self.calls = mode, p or {}, empty, err, []
        self.model, self.answered = model, answered or model
    def resolve(self, site):
        return None if self.mode == "off" else {"site": site, "kind": "classify", "provider": "jev", "model": self.model}
    def _vet(self, row, source, approved=None, prior=None):
        from types import SimpleNamespace
        return None, SimpleNamespace(label=source, keys=(), checkout=None)
    def classify(self, site, items, ask, labels, context=None, source=None, caller=None, timeout=None, attempts=None, **kw):
        self.calls.append((site, ask, dict(items), source))
        if self.mode == "raise":
            raise RuntimeError(self.err)
        q = next(n for n, (a, _) in c.QUESTIONS.items() if a == ask)
        out = {}
        for i, it in items.items():
            if self.mode == "oracle":
                go = WANT[it["words_after_the_letter"]] == "letter"
                p = (0.95 if go else 0.08) if q == "accepts" else (0.04 if go else 0.9)
            else:
                p = self.p.get(q)
            out[i] = {"label": "yes" if (p or 0) >= 0.5 else "no", "p": p}
        return {"items": {} if self.empty else out, "provider": "jev", "model": self.answered}

def fresh(name, gate):
    os.environ["MEMO_STATE_DIR"] = os.path.join(T, "cs-" + name)
    k._gate = lambda: gate
    return gate

def pairs(answers):
    return [(k.condition_words(a), abc) for a in answers if k.condition_words(a) is not None]

def grant(a, options=abc):
    return c.candidate(k, k.condition_words(a), options)[2]

real_fence = k.never_mirrored
k.never_mirrored = lambda repo, rel: None
fresh("offline", None)
say(all(k.pick_of(r["answer"], abc) == ("none", None) for r in rows),
    "no judged line: every corpus answer reads none, as before the rule (nothing reads worse offline)")
rep = c.judge(k, pairs(["B - with tests"]), "regatta")
say(not rep["verdicts"] and "not judged" in rep["why"] and rep["final"] is False,
    "no gate at all: no verdict, and why; passing (a later intake may judge)")

g = fresh("oracle", Gate())
rep = c.judge(k, pairs(r["answer"] for r in rows), "regatta")
asked = {it["words_after_the_letter"] for _, _, items, _ in g.calls for it in items.values()}
say(len(g.calls) == 4 * len(WANT) and all(len(items) == 1 for _, _, items, _ in g.calls)
    and {s for s, _, _, _ in g.calls} == {"keel.letter-condition"},
    "one answer per Jev state: four questions per answer, %d calls on the keel.letter-condition row" % len(g.calls))
say(asked == set(WANT) and all(r["asked"] == (c.shape(k, k.condition_words(r["answer"]) or "", L) is not None) for r in rows),
    "only answers in the closed shape reach the judge: %d of %d" % (len(asked), len(rows)))
yes = {g_ for g_, v in rep["verdicts"].items() if v}
x = c._item("B", "with the other road's cron", "B - with the other road's cron", abc)
say(x["other_options"] == {"A": "one road", "C": "a third way"} and x["named_option"] == "B — another road",
    "the state names the other options apart, so the mixes question can resolve `the other road` (bench row 39)")
def expect(r):
    return ("letter", c.shape(k, k.condition_words(r["answer"]), L)[0]) if r["intended"] == "letter" else ("none", None)
miss = [r["answer"] for r in rows if k.pick_of(r["answer"], abc, judged=yes) != expect(r)]
say(not miss, "judged yes lines: the owner's conditions pick their letter, every refusal and out-of-shape answer reads none (%s)" % miss[:3])
say(rep["judged"] == len(asked) and rep["picked"] == sum(1 for v in WANT.values() if v == "letter"), "the pass reports its count")
before = len(g.calls)
rep = c.judge(k, pairs(r["answer"] for r in rows), "regatta")
say(len(g.calls) == before and {g_ for g_, v in rep["verdicts"].items() if v} == yes,
    "the host's cache: the next pass asks nothing and has the same verdicts")
store = open(os.path.join(T, "cs-oracle", c.STORE)).read()
say("with tests" not in store and "veto" not in store, "the cache holds hashes and verdicts, never the owner's words")
c.judge(k, pairs(["B - with tests"]), "other-repo")
say(len(g.calls) == before + 4, "…keyed by the repo too: another repo's answer is asked again")
g2 = fresh("oracle", Gate(model="jev-1.15.0"))
rep = c.judge(k, pairs(["B - with tests"]), "regatta")
say(not g2.calls and not rep["verdicts"] and "not a benched version" in rep["why"] and rep["final"],
    "a row on a model outside TAKES: never asked, no verdict, the cache's rows unused; final")
g2 = fresh("answered", Gate(answered="jev-1.15.0"))
rep = c.judge(k, pairs(["B - with tests"]), "regatta")
say(len(g2.calls) == 4 and not rep["verdicts"] and not rep["final"], "a reply from a model outside TAKES: no verdict, passing")

g = fresh("roads", Gate())
j = {grant("B - with tests")}
owner = ["B - with tests", "D1: B - with tests", "Taken in chat (%s, 2026-12-13 06:00Z): Other — B - with tests" % k.OWNER,
         '%s, in the chat, 2026-12-13: "B - with tests"' % k.OWNER, "B\t-\twith tests", "B – with tests"]
say([k.pick_of(a, abc, judged=j) for a in owner] == [("letter", "B")] * 6,
    "the owner's roads: the box, an item prefix, a chat tap's Other, the chat quote, a tab and an en dash")
others = ["Relayed from skipper (skipper, 2026-12-13): B - with tests",
          "Taken unattended (%s's yolo, 2026-12-13): B - with tests" % k.OWNER,
          'Delegated in chat, 2026-12-13: "B - with tests"']
got = [k.pick_of(a, abc, judged=j) for a in others] + [k.pick_of("B - with tests", abc, mode="any", judged=j)]
base = [k.pick_of(a, abc) for a in others] + [k.pick_of("B - with tests", abc, mode="any")]
say(got == base and ("letter", "B") not in got,
    "a skipper's relay, a yolo take, a delegation and a Pick: any item read as before, judged line or not (%s)" % got)
say(k.pick_of("B - with tests and docs", abc, judged=j) == ("none", None)
    and k.pick_of("B - with tests", abc[:2], judged=j) == ("none", None)
    and k.pick_of("B - with tests", abc, judged={"0123456789abcdef"}) == ("none", None),
    "a grant is the judged answer's alone: changed words, changed options or a typed hash grant nothing")

def doc(answer, extra=""):
    return ("# Roads (design, 2026-12-15)\n\n- **D1 — which road** (the question)\n  - A — one road\n  - B — another road\n"
            "  - C — a third way\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n  %s\n%s" % (answer, extra))
def d1(text):
    return k.parse(text)[1][0]
g = fresh("lines", Gate())
text = doc("B - with tests")
new, nopick, picked = k.mark_nopicks(text)
say(nopick == ["D1"] and not picked and "answers again with a letter" in new,
    "intake with no judged yes: main's reopen, held in git whoever commits it (review round 2)")
merged, mrep = k.merge(doc(""), {"items": {"D1": "B - with tests"}})
say(mrep["reopened"] == ["D1"] and "Reopened" in merged, "…and a merge (the board's drain, serve, a Save) reopens it alike")
rep = k.judge_conditions(T, pairs(["B - with tests"]))   # T is no checkout: refused, no verdict
say(not g.calls and not rep["verdicts"] and rep["final"] is False, "judge_conditions outside a work tree: refused, nothing asked, passing")
new, nopick, picked = k.mark_nopicks(text, judged=rep)
say(nopick == ["D1"] and "answers again with a letter" in new, "…its reopen is the plain one: a later intake may judge it")
rep = c.judge(k, pairs(["B - with tests"]), "regatta")
new, nopick, picked = k.mark_nopicks(text, judged=rep)
line = next((l for l in new.split("\n") if "(judged " in l), "")
say(picked == ["D1"] and grant("B - with tests") in line and k.PICKED_RE.match(line.strip()),
    "a judged yes: intake's Picked. line naming the grant (%s)" % line.strip()[:80])
it = d1(new)
say(k.item_pick_of(it) == ("letter", "B") and not k.reopened(it, new.split("\n")), "…every reader of the text reads B, not reopened")
say(k.mark_nopicks(new, judged=rep)[0] == new and k.mark_nopicks(new)[0] == new, "…and a second intake adds nothing")
fenced = text + "\n  ```\n  " + line.strip() + "\n  ```\n"
say(k.item_pick_of(d1(fenced)) == ("none", None), "a judged line inside a code fence grants nothing")
relayed = doc("Relayed from skipper (skipper, 2026-12-13): B - with tests", "\n  " + line.strip() + "\n")
say(k.item_pick_of(d1(relayed)) == ("none", None), "a skipper's relay under a judged line still reads by the closed shapes")
g = fresh("judged-no", Gate("fixed", {"accepts": 0.2, "rejects": 0.9, "defers": 0.05, "mixes": 0.05}))
rep = c.judge(k, pairs(["B - with tests"]), "regatta")
new, nopick, picked = k.mark_nopicks(text, judged=rep)
say(nopick == ["D1"] and not picked and rep["verdicts"] == {grant("B - with tests"): False}, "a judged no: the reopen, as any none")
yes_rep = {"verdicts": {grant("B - with tests"): True}}
say(k.mark_nopicks(text, others={"D1"}, judged=yes_rep)[1] == ["D1"],
    "a yes for words someone else wrote in the box (others): never a judged line, the reopen")

def failing(name, err, retry_free):
    g = fresh(name, Gate("raise", err=err))
    rep = c.judge(k, pairs(["B - with tests"]), "regatta", retry=False)
    say(not rep["verdicts"] and "not judged" in (rep["why"] or "") and not rep["final"], "%s: no verdict, and why; passing" % name)
    c.judge(k, pairs(["B - with tests"]), "regatta", retry=False)
    return g
g = failing("no key", "no TYPESAFE_API_KEY in the environment", True)
say(len(g.calls) == 8 and not os.path.exists(os.path.join(T, "cs-no key", c.STORE)),
    "…a key the process cannot read is never cached: even the lookout's plumb asks again")
g = failing("vendor down", "vendor down", False)
say(len(g.calls) == 4, "…a vendor that errs is cached as failed: the plumb skips it within the hour")
c.judge(k, pairs(["B - with tests"]), "regatta")
say(len(g.calls) == 8, "…an attended intake or --judge asks again regardless")
c.judge(k, pairs(["B - with tests"]), "regatta", retry=False, now=time.time() + c.RETRY_AFTER + 1)
say(len(g.calls) == 12, "…and the plumb after the hour")

g = fresh("off", Gate("off"))
rep = c.judge(k, pairs(["B - with tests"]), "regatta")
say(not g.calls and not rep["verdicts"] and "row is off" in rep["why"] and rep["final"], "an off row: nothing asked, no verdict, final")
new, nopick, picked = k.mark_nopicks(text, judged=rep)
line = next((l for l in new.split("\n") if "Reopened" in l), "")
say(nopick == ["D1"] and k.NOPICK_RE.match(line) and "go to no judge" in line and "letter alone" in line,
    "…its reopen says this repo's words go to no judge: the letter alone, the condition in a comment")

def fixed(name, p, empty=False, want=None, what=""):
    g = fresh(name, Gate("fixed", p, empty))
    got = c.judge(k, pairs(["B - with tests"]), "regatta")["verdicts"].get(grant("B - with tests"))
    say(got == want, what + " (%s)" % (got,))
    return g
g = fixed("low", {"accepts": 0.6, "rejects": 0.05, "defers": 0.05, "mixes": 0.05}, want=False, what="low confidence (accepts 0.6): a judged no")
rep = c.judge(k, pairs(["B - with tests"]), "regatta")
say(len(g.calls) == 4 and rep["verdicts"].get(grant("B - with tests")) is False, "…cached: a poll never asks twice")
fixed("defers", {"accepts": 0.95, "rejects": 0.05, "defers": 0.5, "mixes": 0.05}, want=False, what="goes ahead but may put it off (defers 0.5): no")
fixed("mixes", {"accepts": 0.95, "rejects": 0.05, "defers": 0.05, "mixes": 0.35}, want=False, what="goes ahead but mixes in another option (0.35): no")
fixed("clear", {"accepts": 0.95, "rejects": 0.05, "defers": 0.05, "mixes": 0.05}, want=True, what="clear on all four: yes")
fixed("no p", {"accepts": 0.95, "rejects": None, "defers": 0.05, "mixes": 0.05}, what="a reply without a probability: no verdict, never a no")
fixed("empty", {"accepts": 0.95}, empty=True, what="a reply missing the answer's item: no verdict, never a no")

g = fresh("fence", Gate())
k.never_mirrored = lambda repo, rel: "%s is private — it is never mirrored" % repo if "vault" in str(repo) else None
rep = c.judge(k, pairs(["B - with tests"]), "vault")
say(not g.calls and "private" in rep["why"] and rep["final"], "a guarded repo's answers are never sent; final")
say("go to no judge" in k.mark_nopicks(text, judged=rep)[0],
    "…an open repo's yes for the same words never reaches its take-in: each road hands its own report (review round 2)")
rep = c.judge(k, pairs(["B - with tests"]), "helm-ask-mirror.git", where=os.path.join(T, "vault", ".git", "helm-ask-mirror.git"))
say(not g.calls and "private" in rep["why"], "…nor by a copy named otherwise inside one: the whole path is fenced")

# S1's fence, end to end with the real gate list (keel_config guards `vault`): helm's poll mirror inside a guarded
# checkout, and a work tree cloned into it, never reach the judge, whatever their own folder is named
k.never_mirrored = real_fence
def run(*a, cwd=None):
    subprocess.run(a, cwd=cwd, check=True, capture_output=True)
V = os.path.join(T, "fence", "vault")
os.makedirs(os.path.join(V, "docs"))
run("git", "init", "-q", V)
open(os.path.join(V, "docs", "d.md"), "w").write(doc("B - with tests"))
run("git", "add", "-A", cwd=V)
run("git", "commit", "-qm", "D1", cwd=V)
mirror = os.path.join(V, ".git", "helm-ask-mirror.git")
run("git", "clone", "-q", "--bare", V, mirror)
inner = os.path.join(V, ".git", "helm-ask-clone")
run("git", "clone", "-q", V, inner)
g = fresh("mirror", Gate())
p = pairs(["B - with tests"])
r1 = k.judge_conditions(mirror, p)
r2 = k.judge_conditions(inner, p)
r3 = k.judge_conditions(V, p)
say(not g.calls and all("not judged" in (r or {}).get("why", "") for r in (r1, r2, r3))
    and [r["final"] for r in (r1, r2, r3)] == [False, True, True],
    "the poll mirror in a guarded checkout, a clone inside it and the checkout itself: the stand-in gate was never called (%s)"
    % [(r or {}).get("why", "")[:50] for r in (r1, r2, r3)])
k.never_mirrored = lambda repo, rel: None
rep = k.judge_conditions(os.path.join(T, "no-such-repo"), pairs(["B - with tests"]))
say("not judged" in rep["why"] and not rep["final"], "an intake road whose repo will not read: passing, never a raise")
PY
KEEL="$B/keel" T="$T" CORPUS="$B/../bench/letter-conditions.jsonl" python3 "$T/conditions.py" > "$T/conditions.out" 2>&1
check "$(grep -c "^ok  " "$T/conditions.out")" "46" "every letter-and-condition case"
lacks "$T/conditions.out" "FAIL" "…none misread"
grep "^FAIL" "$T/conditions.out" | sed 's/^/         | /'
lacks "$T/conditions.out" "Traceback" "…none raised"
# S19 keeps its source and cache cases independently runnable through check --only.
if ! bash "$(dirname "$0")/picks_sources.sh"; then
  echo "  FAIL S19 source vet, cache and intake"
  fails=$((fails+1))
fi
# the verb, on a doc: the reading, and --judge under keel_config's off row asks nothing and leaves it pending
R5="$T/cond"; git init -q "$R5"; mkdir -p "$R5/docs"
cat > "$R5/docs/d.md" <<'EOF'
# Roads — which road the build takes (design, 2026-12-15)

Status: proposed — 1 of 1 decision answered · action plan: 0 of 1 steps done

- **D1 — which road** (the one question)
  - A — one road
  - B — another road

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Action plan — the steps

- **S1 — build it** — the work · session `worker` · after: D1 · status: not started
EOF
git -C "$R5" add -A; git -C "$R5" commit -qm "Docs: the design" -m "$AGENT"
# the owner's answer, in a commit of the owner's (no agent trailer): the hold starts here while it reads none
python3 - "$R5/docs/d.md" <<'PY'
import sys
p = sys.argv[1]
s = open(p).read()
open(p, "w").write(s.replace("  ➤ Answer:\n", "  ➤ Answer:\n  B - with tests\n", 1))
PY
git -C "$R5" commit -qam "D1"
(cd "$R5" && python3 "$B/keel" conditions docs/d.md --judge) > "$T/cond.out" 2>&1
has "$T/cond.out" "keel.letter-condition row is off" "keel conditions --judge under keel_config's off row says so"
has "$T/cond.out" "D1  none: no judge reads this repo here" "…reads D1 as none: an off row is final here"
has "$T/cond.out" "reopened: D1 (written, not committed)" "…and writes main's reopen, as any none (review round 2)"
has "$R5/docs/d.md" "go to no judge here, so a letter with words after it reads as none" "…worded for the letter alone"
check "$([ -e "$T/config/logs/gate.jsonl" ] && echo called || echo none)" "none" "…and nothing left the host"
git -C "$R5" checkout -q -- docs/d.md
check "$(cd "$R5" && python3 "$B/keel" parse docs/d.md | python3 -c 'import json,sys; print(json.load(sys.stdin)["items"][0]["pick"])')" "none" "parse: the unjudged answer picks none"
(cd "$R5" && python3 "$B/keel" held docs/d.md S1) > "$T/cond-held.out" 2>&1; rc=$?
check "$rc" "3" "keel held: the unjudged answer holds S1, as before the rule"
has "$T/cond-held.out" "its answer picks no listed option" "…where no judge reads the repo, held says the no-pick's own line"
lacks "$T/cond-held.out" "judged reading" "…never a wait for a judge that will not come"
# an intake that can judge (a stand-in gate's yes, run as `keel conditions --judge`) writes the judged line; committed by
# a session's checkpoint, it releases the hold, and every reader on any host reads B from the text alone
cat > "$T/cond-judge.py" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader
argv, sys.argv = sys.argv[1:], ["keel"]   # the verb to run: held, or conditions --judge
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
c = k._conditions()
class Gate:
    def resolve(self, site):
        return {"site": site, "provider": "jev", "model": "jev-1.14.0"}
    def _vet(self, row, source, approved=None, prior=None):
        from types import SimpleNamespace
        return None, SimpleNamespace(label=prior, keys=(prior,), checkout=None)
    def classify(self, site, items, ask, labels, **kw):
        q = next(n for n, (a, _) in c.QUESTIONS.items() if a == ask)
        return {"items": {i: {"label": "yes" if q == "accepts" else "no", "p": 0.95 if q == "accepts" else 0.02}
                          for i in items}, "model": "jev-1.14.0"}
k._gate = lambda: Gate()
k.never_mirrored = lambda repo, rel: None
sys.exit(k.main(argv))
PY
(cd "$R5" && KEEL="$B/keel" MEMO_STATE_DIR="$T/cond-state" python3 "$T/cond-judge.py" held docs/d.md S1) > "$T/cond-held2.out" 2>&1; rc=$?
check "$rc" "3" "where a judge could read it (a stand-in row on), held still holds S1"
has "$T/cond-held2.out" "wait for a judged reading" "…and says it waits for a judged reading, not a new answer"
lacks "$T/cond-held2.out" "keel conditions" "…naming the roads, never a command a builder could run (review round 2)"
(cd "$R5" && KEEL="$B/keel" MEMO_STATE_DIR="$T/cond-state" python3 "$T/cond-judge.py" conditions docs/d.md --judge) > "$T/cond-judge.out" 2>&1
has "$T/cond-judge.out" "picked: D1 (written, not committed)" "conditions --judge with a judge's yes: intake's judged line written"
has "$R5/docs/d.md" "(judged " "…the line names its grant"
git -C "$R5" commit -qam "Checkpoint: D1 taken in" -m "$AGENT"
check "$(cd "$R5" && python3 "$B/keel" held docs/d.md S1 >/dev/null 2>&1; echo $?)" "0" "…committed, it releases S1, with no verdict on this host (an empty state dir)"
check "$(cd "$R5" && python3 "$B/keel" conditions docs/d.md)" "  D1  picked (B)" "…keel conditions names the pick"
check "$(cd "$R5" && python3 "$B/keel" parse docs/d.md | python3 -c 'import json,sys; print(json.load(sys.stdin)["items"][0]["pick"])')" "letter" "…parse reads a letter"
# the owner changes the words: the line's grant is the old answer's, so the new one is pending and held again
python3 - "$R5/docs/d.md" <<'PY'
import sys
p = sys.argv[1]
s = open(p).read()
open(p, "w").write(s.replace("  B - with tests\n", "  B - with tests and docs\n", 1))
PY
git -C "$R5" commit -qam "D1 again"
check "$(cd "$R5" && python3 "$B/keel" parse docs/d.md | python3 -c 'import json,sys; print(json.load(sys.stdin)["items"][0]["pick"])')" "none" "a changed answer inherits no grant: none"
check "$(cd "$R5" && python3 "$B/keel" held docs/d.md S1 >/dev/null 2>&1; echo $?)" "3" "…and S1 is held again"
# review round 2: an answer intake could not judge holds in git whoever commits the take-in. A fresh repo with the empty
# design (R5's first commit), an answer the box takes; setbox writes the box as a commit would carry it
cond_repo() { rm -rf "$1"; git init -q "$1"; mkdir -p "$1/docs"
  git -C "$R5" show "$(git -C "$R5" rev-list --max-parents=0 HEAD):docs/d.md" > "$1/docs/d.md"
  git -C "$1" add -A; git -C "$1" commit -qm "Docs: the design" -m "$AGENT"; }
setbox() { python3 - "$1/docs/d.md" "$2" <<'PY'
import re, sys
p, a = sys.argv[1], sys.argv[2]
s = open(p).read()
open(p, "w").write(re.sub(r"(  ➤ Answer:\n)(  [^\n]+\n)?", lambda m: m.group(1) + "  " + a + "\n", s, count=1))
PY
}
R6="$T/cond-merge"; cond_repo "$R6"
printf '{"items": {"D1": "B - but not this week"}}\n' > "$T/cond-ans.json"
(cd "$R6" && python3 "$B/keel" merge docs/d.md "$T/cond-ans.json" --write) > "$T/cond-merge.out" 2>&1
git -C "$R6" commit -qam "Checkpoint: the owner's chat answer taken in" -m "$AGENT"
has "$R6/docs/d.md" "**Reopened.** no listed option picked" "merge --write of an unjudged \`B - <words>\`: intake's reopen"
check "$(cd "$R6" && python3 "$B/keel" held docs/d.md S1 >/dev/null 2>&1; echo $?)" "3" "…committed under an agent's trailer, it still holds S1"
# a session road's take-in is judged at take-in or not at all (review round 3): with a judge that could answer now, held
# names the owner's new answer, never a judged reading no road will make, and `conditions` says why it is none
(cd "$R6" && KEEL="$B/keel" MEMO_STATE_DIR="$T/cond-state6" python3 "$T/cond-judge.py" held docs/d.md S1) > "$T/cond-held6.out" 2>&1
has "$T/cond-held6.out" "its answer picks no listed option" "…a session's take-in: held says the no-pick's own line, a judge on or not"
lacks "$T/cond-held6.out" "judged reading" "…never a wait for a judged reading"
(cd "$R6" && KEEL="$B/keel" MEMO_STATE_DIR="$T/cond-state6" python3 "$T/cond-judge.py" conditions docs/d.md) > "$T/cond-list6.out" 2>&1
has "$T/cond-list6.out" "D1  none: a session's commit gave it, not judged" "…and keel conditions reads it as none, not pending"
R7="$T/cond-squash"; cond_repo "$R7"; git -C "$R7" checkout -qb claude/x
setbox "$R7" "B - but not this week"; git -C "$R7" commit -qam "D1"
(cd "$R7" && python3 "$B/keel" conditions docs/d.md --judge) >/dev/null 2>&1
git -C "$R7" commit -qam "Checkpoint: intake" -m "$AGENT"
git -C "$R7" reset -q --soft main; git -C "$R7" commit -qm "Docs: D1 answered" -m "$AGENT"
check "$(git -C "$R7" rev-list --count main..HEAD) $(cd "$R7" && python3 "$B/keel" held docs/d.md S1 >/dev/null 2>&1; echo $?)" "1 3" \
  "the owner's answer and intake's reopen squashed into one agent-trailer commit (a /finish curation): S1 still held"
# a builder's box edit into `B - <words>` is never judged into a grant: released_picks (keel pull's fast-forward road) with
# a judge that says yes leaves it held; the owner's own `B - <words>` after it is judged and taken in
cat > "$T/cond-released.py" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
sys.argv = ["keel"]
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
c = k._conditions()
class Gate:
    def resolve(self, site):
        return {"site": site, "provider": "jev", "model": "jev-1.14.0"}
    def _vet(self, row, source, approved=None, prior=None):
        from types import SimpleNamespace
        return None, SimpleNamespace(label=prior, keys=(prior,), checkout=None)
    def classify(self, site, items, ask, labels, **kw):
        q = next(n for n, (a, _) in c.QUESTIONS.items() if a == ask)
        return {"items": {i: {"label": "x", "p": 0.95 if q == "accepts" else 0.02} for i in items}, "model": "jev-1.14.0"}
k._gate = lambda: Gate()
k.never_mirrored = lambda repo, rel: None
top = Path(os.environ["R"])
k.released_picks(top, "docs/d.md", top / "docs/d.md")
PY
R8="$T/cond-builder"; cond_repo "$R8"
setbox "$R8" "B, but not this week"; git -C "$R8" commit -qam "D1"
(cd "$R8" && KEEL="$B/keel" R="$R8" MEMO_STATE_DIR="$T/cond-state8" python3 "$T/cond-released.py") > "$T/cond-r8a.out" 2>&1
has "$R8/docs/d.md" "**Reopened.** no listed option picked" "the owner's none fast-forwarded in: released_picks writes the reopen"
git -C "$R8" commit -qam "Checkpoint: intake" -m "$AGENT"
# a builder's box edit no commit carries yet, then keel pull's release with a judge that says yes: the working copy is
# read too, so nothing is judged into a grant (review round 3)
setbox "$R8" "B - with tests"
(cd "$R8" && KEEL="$B/keel" R="$R8" MEMO_STATE_DIR="$T/cond-state8" python3 "$T/cond-released.py") > "$T/cond-r8u.out" 2>&1
lacks "$R8/docs/d.md" "(judged " "an uncommitted \`B - <words>\` in the box with a judge that says yes: no judged line"
git -C "$R8" commit -qam "Checkpoint: the box edit" -m "$AGENT"
check "$(cd "$R8" && python3 "$B/keel" held docs/d.md S1 >/dev/null 2>&1; echo $?)" "3" "…committed by the session's checkpoint, S1 still held"
git -C "$R8" reset -q --hard HEAD~1
setbox "$R8" "B - with tests"; git -C "$R8" commit -qam "Checkpoint: a builder restates the box" -m "$AGENT"
(cd "$R8" && KEEL="$B/keel" R="$R8" MEMO_STATE_DIR="$T/cond-state8" python3 "$T/cond-released.py") > "$T/cond-r8b.out" 2>&1
lacks "$R8/docs/d.md" "(judged " "a builder's \`B - <words>\` with a judge that says yes: no judged line (review round 2)"
check "$(git -C "$R8" status --porcelain) $(cd "$R8" && python3 "$B/keel" held docs/d.md S1 >/dev/null 2>&1; echo $?)" " 3" "…nothing written, S1 still held"
setbox "$R8" "B - with tests and docs"; git -C "$R8" commit -qam "D1 again"
(cd "$R8" && KEEL="$B/keel" R="$R8" MEMO_STATE_DIR="$T/cond-state8" python3 "$T/cond-released.py") > "$T/cond-r8c.out" 2>&1
has "$T/cond-r8c.out" "picked: D1" "the owner's own \`B - <words>\` after it: judged and taken in"
git -C "$R8" commit -qam "Checkpoint: keel pull" -m "$AGENT"
check "$(cd "$R8" && python3 "$B/keel" held docs/d.md S1 >/dev/null 2>&1; echo $?)" "0" "…committed, it releases S1"

# a Course doc: D1 with two options and an empty box, S1 after D1, S2 after S1 — written by an agent
R="$T/repo"; git init -q "$R"; mkdir -p "$R/docs"
cat > "$R/docs/d.md" <<'EOF'
# Roads — which road the build takes (design, 2026-11-03)

Status: proposed — 0 of 1 decision answered · action plan: 0 of 2 steps done

- **D1 — which road** (the one question)
  - A — one road
  - B — another road

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Action plan — the steps

- **S1 — build it** — the work · session `worker` · after: D1 · status: not started
- **S2 — measure** — later · session `worker` · after: S1 · status: not started
EOF
git -C "$R" add -A; git -C "$R" commit -qm "Docs: the design" -m "$AGENT"
BASE=$(git -C "$R" rev-parse HEAD)
k() { (cd "$R" && python3 "$B/keel" "$@"); }
answer() {  # <text>: the box's words, nothing else changed
  python3 - "$R/docs/d.md" "$1" <<'PY'
import re, sys
p, a = sys.argv[1], sys.argv[2]
s = open(p).read()
s = re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  " + a + "\n", s, count=1)
open(p, "w").write(s)
PY
}
reply() {  # <bold word> <text>: a reply under D1, as a builder writes one
  python3 - "$R/docs/d.md" "$1" "$2" <<'PY'
import sys
p, w, t = sys.argv[1:4]
s = open(p).read()
s = s.replace("\n## Action plan", "\n  > **%s** %s\n\n## Action plan" % (w, t), 1)
open(p, "w").write(s)
PY
}
held() { k held docs/d.md "$@" > "$T/held.out" 2>&1; echo $?; }

echo "answer shapes: exact page markers, whole chat labels, and a fixed legacy corpus"
cat > "$T/shapes.py" <<'PY'
import contextlib, hashlib, io, json, os, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest.mock import patch
sys.argv = ["keel"]
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
options = [("A", "one road"), ("B", "another road"), ("C", "a third way")]
tap = k.CHAT_ANSWER % ("2026-11-25 10:00Z", "%s")
for body, want in [
    ("A — one road", ("letter", "A")),
    ("B — another road (Recommended)", ("letter", "B")),
    ("A — one road, C — a third way", ("none", None)),
    ("A — one road, but no", ("none", None)),
    ("A — one road\nNo, C instead", ("none", None)),
    ("B — another road\n\n**Sam, 2026-11-25:** cap it at 20 minutes", ("letter", "B")),
    ("B — another road, but no\n\n**Sam, 2026-11-25:** a note", ("none", None)),
    ("B — another road\n\nNo, C instead", ("none", None)),
    ("B — another road\n\n**Other, 2026-11-25:** a note", ("none", None)),
    ("B — another road **Sam, 2026-11-25:** a note", ("none", None)),
    ("A — one", ("none", None)), ("A — another road", ("none", None)),
    ("A — please", ("none", None)), ("D — one road", ("none", None)),
    ("Other — as recommended", ("recommended", None)),
]:
    assert k.pick_of(tap % body, options) == want, body
assert k.pick_of(tap % "B — another road **Sam, 2026-11-25:** a note", options, "old") == ("letter", "B")
assert k.pick_of(tap % "B — another road **Sam, 2026-11-25:** a note", options, "new") == ("none", None)
assert k.pick_of(tap % "B — another road, extra **Sam, 2026-11-25:** a note", options, "old") == ("none", None)
assert k.pick_of(tap % "B — another road **Other, 2026-11-25:** a note", options, "old") == ("none", None)
for opts in [options, [("A", "same: first road"), ("B", "same: second road")],
             [("A", "one two three four five six"), ("B", "No — do nothing")]]:
    for letter, label, _ in k.light_options({"options": opts, "recommended": "B"}):
        assert k.pick_of(tap % (letter + " — " + label), opts) == ("letter", letter), label
        assert k.light_letter(label + ", another chip", opts) is None
        assert k.pick_of(tap % (letter + " — " + label + ", another chip"), opts) == ("none", None)
doc = """# Fixture

## Decisions

- **D1 — Choose a road.**
  - A — one road
  - B — another road
  - C — a third way

  Reversible: yes

  ➤ Recommended: B

  ➤ Answer:
  %s

---
"""
# Exercise the real writer, merge and no-pick intake; only transcript retrieval is supplied in memory.
annotated = doc.replace("one road", "Voice Memos").replace("another road", "Files") % ""
for old in (False, True):
    fixture = annotated.replace("  ➤ Recommended: B\n\n", "") if old else annotated
    chip = "Files" if old else "Files (Recommended)"
    question = k.light_question(k.parse(fixture)[1][0])
    for number, note in enumerate(("cap it at 20 minutes", "Keep the note.\n\nA second paragraph.")):
        memo = Path(os.environ["T"]) / ("annotated-%s-%d.md" % ("old" if old else "new", number))
        memo.write_text(fixture)
        uses = {"tap": (1795600800, {"questions": [{"question": question}]})}
        results = {"tap": (1795600840, {"answers": {question: chip},
                                      "annotations": {question: {"notes": note}}})}
        with patch.object(k, "light_transcripts", return_value=["fixture"]), \
                patch.object(k, "light_records", return_value=(uses, results)), contextlib.redirect_stdout(io.StringIO()):
            assert k.light_write(memo, "annotation regression", review="light-ok", session="fixture") == 0
        lines, items, _ = k.parse(memo.read_text())
        it = items[0]
        assert k.pick_of(it["answer"], it["options"], it["shape"]) == ("letter", "B")
        assert k.answered(it, lines) and k.yolo_settled(it, lines) and not k.nopick_marked(it, lines)
        assert " ".join(note.split()) in " ".join(it["answer"].split())
        # S1's landing review, round 2's claim: a second intake (keel pull's) and a later Save never reopen the tap
        assert k.mark_nopicks(memo.read_text())[1] == []
        again, report = k.merge(memo.read_text(), {"items": {}}, today="2026-11-26")
        assert not report["reopened"] and k.item_pick_of(k.parse(again)[1][0]) == ("letter", "B")
for marker in ("= recommended", "= recommended (accept all)", "= RECOMMENDED (accept all)"):
    new, report = k.merge(doc % "", {"items": {"D1": marker}}, today="2026-11-25")
    lines, items, _ = k.parse(new)
    it = items[0]
    assert k.pick_of(it["answer"], it["options"], it["shape"]) == ("recommended", None)
    assert not report["reopened"] and k.answered(it, lines) and k.yolo_settled(it, lines)
    assert k.pick_letter(it) == "B"
for bad in ("= recommended (accept all), but no", "= recommended (accept all)\nNo",
            "= recommended (accept any)", "= recommended (accept all) please",
            tap % "A — one road, C — a third way"):
    new, report = k.merge(doc % "", {"items": {"D1": bad}}, today="2026-11-25")
    assert report["reopened"] == ["D1"], bad
    assert k.item_pick(k.parse(new)[1][0]) == "none", bad
# Frozen synthetic answers, independent of repository docs or an overlay. The digest was read with
# origin/main's classifier; intentional repairs above stay outside this compatibility corpus.
corpus = ["", "A", "B", "C", "as recommended", "yes", "your call", "another road",
          "A, not C", "A + C", "A, C", "none", "B, but change it", "B?", "= recommended",
          tap % "B — another road", tap % "Other — as recommended"]
digest = hashlib.sha256()
for old in (False, True):
    for answer in corpus:
        text = doc % answer
        if old:
            text = text.replace("  ➤ Recommended: B\n\n", "")
        lines, items, fb = k.parse(text)
        it = items[0]
        reading = [items, fb, k.pick_of(it["answer"], it["options"], it["shape"]),
                   k.answered(it, lines), k.yolo_settled(it, lines), k.reopened(it, lines),
                   k.pick_letter(it), k.decision_tier(it, lines), k.lint(text),
                   k.decision_html(it, {"lines": lines, "anchors": {}})]
        digest.update(json.dumps(reading, ensure_ascii=False, sort_keys=True).encode())
assert digest.hexdigest() == "f4ae80a2e8fe06870ec5fbdc441c31c309f2e0c950f33604f16d3b4906ac5851", digest.hexdigest()
print("whole labels, marker intake and 34 legacy readings passed")
PY
KEEL="$B/keel" T="$T" python3 "$T/shapes.py" > "$T/shapes.out" 2>&1
check "$?" "0" "answer shapes and fixed compatibility corpus"
cat "$T/shapes.out"

echo "the owner's no-pick answer holds the step after it"
answer "I don't like any of these options, the finish should be like any other task"
git -C "$R" commit -qam "the owner's answer"
check "$(held S1)" "3" "held: S1's after: names D1, whose answer picks none"
has "$T/held.out" "held: docs/d.md S1 waits on D1" "…naming the step and the item"
has "$T/held.out" "given on the doc's page or on GitHub" "…and what releases it (fix round 2, item 16)"
lacks "$T/held.out" "Design-pass:" "…never the recipe a builder could follow (fix round 2, item 15)"
check "$(held S2)" "0" "S2 waits on S1 alone: not held"
check "$(held)" "3" "no step named: every step of the doc judged"
k lint --strict docs/d.md > "$T/lint.out" 2>&1
has "$T/lint.out" "D1 (line 13): its answer picks no listed option (pick: none)" "lint --strict warns on a none"
k lint docs/d.md > "$T/lint.out" 2>&1
lacks "$T/lint.out" "pick: none" "plain lint stays quiet on an answered doc"
k parse docs/d.md > "$T/parse.json"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["items"][0]["pick"])' "$T/parse.json")" "none" "parse: the item's pick"
NOPICKED=$(git -C "$R" rev-parse HEAD)

echo "a builder's reply, or its own edit of the box, releases nothing"
reply "Revised." "taken as the owner wrote it, rebuilt"
git -C "$R" commit -qam "builder: revised" -m "$AGENT"
check "$(held S1)" "3" "a builder's Revised. under it: still held"
reply "Applied." "in round 2"
git -C "$R" commit -qam "builder: applied" -m "$AGENT"
check "$(held S1)" "3" "a builder's Applied. under it: still held"
answer "B"
git -C "$R" commit -qam "builder: the box" -m "$AGENT"
check "$(held S1)" "3" "a builder's commit that rewrites the box to a letter: still held"
cat > "$T/pstat.py" <<'PY2'
import os, sys
from importlib.machinery import SourceFileLoader
sys.argv = ["keel"]
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
print(*k.pick_status(os.environ["DOC"]))
PY2
check "$(cd "$R" && KEEL="$B/keel" DOC=docs/d.md python3 "$T/pstat.py")" "{'D1': 'letter'} ['D1']" "status --json's held agrees with keel held under a box a builder rewrote (round 3)"

echo "the owner's new Answer releases it, judged afresh"
git -C "$R" checkout -q -b again "$NOPICKED"
answer "B"
git -C "$R" commit -qam "the owner answers again"
check "$(held S1)" "0" "the owner's new Answer that picks: released"
answer "still none of these, a third road"
git -C "$R" commit -qam "the owner, a second no-pick"
check "$(held S1)" "3" "a second no-pick answer of the owner's: held again"
git -C "$R" checkout -q -b web "$NOPICKED"
answer "A"
GIT_COMMITTER_NAME=GitHub git -C "$R" commit -qam "builder: the box, rebase-merged" -m "$AGENT"
check "$(held S1)" "3" "a builder's box edit GitHub committed (Rebase and merge keeps its trailer): still held (round 3)"
git -C "$R" checkout -q -b web2 "$NOPICKED"
answer "A"
GIT_COMMITTER_NAME=GitHub git -C "$R" commit -qam "Update d.md"
check "$(held S1)" "0" "a GitHub web edit, no agent trailer: the owner's, released"
git -C "$R" checkout -q -b codex "$NOPICKED"
answer "B"; git -C "$R" commit -qam "builder: the box" -m "Co-Authored-By: Codex gpt-5"
check "$(held S1)" "3" "a Codex session's box edit: still held, as a Claude session's is (round 4)"
git -C "$R" checkout -q -b emptied "$NOPICKED"
answer ""; git -C "$R" commit -qam "Update d.md"
check "$(held S1)" "3" "the owner emptying the box: still held, only a pick releases (round 4)"
git -C "$R" checkout -q -b twice "$NOPICKED"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("\n## Action plan", "\n- **D1 — the same id again**\n\n## Action plan", 1))
PY2
git -C "$R" commit -qam "a D-id twice"
k held docs/d.md S1 > "$T/held.out" 2>&1; check "$?" "4" "a doc keel cannot parse (a D-id twice): could not judge, exit 4, never not held (round 4; fix round 2, item 11)"
has "$T/held.out" "could not tell" "…said so"
check "$(tail -n 1 "$T/held.out" | cut -c1-15)" "could not tell:" "…on its last line, which dispatch and pickup quote (round 5)"

echo "a fresh architect's Design-pass commit releases it"
git -C "$R" checkout -q -b pass "$NOPICKED"
reply "Revised." "design pass: the road is a task like any other; the options rewritten below"
git -C "$R" commit -qam "Docs: the design pass" -m "Design-pass: docs/d.md D1" -m "$AGENT"
check "$(held S1)" "0" "a commit carrying Design-pass: docs/d.md D1: released"
git -C "$R" checkout -q -b otherpass "$NOPICKED"
reply "Revised." "x"; git -C "$R" commit -qam "Docs: another" -m "Design-pass: docs/record/d.md D1" -m "$AGENT"
check "$(held S1)" "3" "a Design-pass naming another doc of the same name, on a commit touching this one, releases nothing"

echo "a brief names its steps"
git -C "$R" checkout -q -b briefs "$NOPICKED"
printf 'Task: build S1\nSteps: S1 of docs/d.md\n' > "$T/b1.md"
(cd "$R" && python3 "$B/keel" held --brief - < "$T/b1.md") > "$T/held.out" 2>&1; check "$?" "3" "a brief's Steps: line names a held step"
printf 'Task: build it\nDone means: `keel step %s/docs/d.md S1 done --branch x --stamp`\n' "$R" > "$T/b2.md"
check "$(k held --brief "$T/b2.md" >/dev/null 2>&1; echo $?)" "3" "a brief's keel step call names it, by absolute path"
printf 'Task: build it\nSteps: S1 of /srv/someone/projects/repo/docs/d.md\n' > "$T/b2b.md"
check "$(k held --brief "$T/b2b.md" >/dev/null 2>&1; echo $?)" "3" "a doc named by another Mac's checkout of this repo: judged here (round 3)"
printf 'Task: build it\nSteps: S1 of /srv/someone/projects/other/docs/d.md\n' > "$T/b2c.md"
k held --brief "$T/b2c.md" > "$T/held.out" 2>&1; check "$?" "4" "another repo's same-named doc: not judged as this one's (round 3), exit 4 (fix round 2, item 14)"
has "$T/held.out" "is not a doc of this repo" "…said so"
printf 'Task: build it\nSteps: S1 of ./docs/d.md\n' > "$T/b2d.md"
k held --brief "$T/b2d.md" > "$T/held.out" 2>&1; check "$?" "3" "./docs/d.md is docs/d.md (round 4)"
has "$T/held.out" "held: docs/d.md S1" "…named as the trailer names it"
printf 'Do: run the suite until it is green, then `keel step docs/d.md S1 done --stamp`\n' > "$T/b2e.md"
check "$(k held --brief "$T/b2e.md" >/dev/null 2>&1; echo $?)" "3" "a keel step call after an \"until\" earlier on its line is still named (round 4)"
printf 'Task: measure\nSteps: S2 of docs/d.md\n' > "$T/b3.md"
check "$(k held --brief "$T/b3.md" >/dev/null 2>&1; echo $?)" "0" "a brief naming S2 alone: not held"
printf 'Task: nothing named\n' > "$T/b4.md"
k held --brief "$T/b4.md" > "$T/held.out" 2>&1; check "$?" "0" "a brief naming no step: not held"
has "$T/held.out" "not held: no step named" "…said so"
check "$(k held --brief "$T/b1.md" --ref "$BASE" >/dev/null 2>&1; echo $?)" "0" "read at the ref before the answer: not held"

echo "intake: a Save's merge reopens a no-pick answer"
git -C "$R" checkout -q -b save "$BASE"
printf '{"items": {"D1": "I do not like any of these"}}\n' > "$T/a.json"
k merge docs/d.md "$T/a.json" --write > "$T/merge.out" 2>&1
has "$T/merge.out" "reopened, no listed option picked: D1" "merge says what it reopened"
has "$R/docs/d.md" "  > **Reopened.** no listed option picked — Sam answers again with a letter" "…the reopen under the item"
check "$(grep -c 'no listed option picked —' "$R/docs/d.md")" "1" "…once"
k parse docs/d.md > "$T/parse.json"
check "$(python3 -c 'import json,sys; i=json.load(open(sys.argv[1]))["items"][0]; print(i["reopened"], i["answered"])' "$T/parse.json")" "True False" "the item reads open again"
git -C "$R" commit -qam "Save" -m "$AGENT"
check "$(held S1)" "3" "a reopen a checkpoint committed holds too (a session's commit took the Save in)"
reply "Revised." "rebuilt on the owner's words"
k parse docs/d.md > "$T/parse.json"
check "$(python3 -c 'import json,sys; i=json.load(open(sys.argv[1]))["items"][0]; print(i["reopened"])' "$T/parse.json")" "True" "a builder's Revised. after the reopen keeps it reopened in the text"
git -C "$R" checkout -q -- docs/d.md
k merge docs/d.md "$T/a.json" --write > "$T/merge.out" 2>&1
check "$(grep -c 'no listed option picked —' "$R/docs/d.md")" "1" "a second Save of the same words writes no second reopen"
printf '{"items": {"D1": "B"}}\n' > "$T/b.json"; printf '{"items": {"D1": "I do not like any of these options either"}}\n' > "$T/none.json"
k merge docs/d.md "$T/b.json" --write > "$T/merge.out" 2>&1
lacks "$T/merge.out" "reopened" "a Save that picks reopens nothing"
k parse docs/d.md > "$T/parse.json"
check "$(python3 -c 'import json,sys; i=json.load(open(sys.argv[1]))["items"][0]; print(i["pick"], i["reopened"], i["answered"])' "$T/parse.json")" "letter False True" "the owner's pick: the reopen no longer binds"
git -C "$R" checkout -q -- docs/d.md

echo "a carried doc keeps its hold"
git -C "$R" checkout -q -b carry "$BASE"
git -C "$R" show save:docs/d.md > "$R/docs/d.md"
git -C "$R" commit -qam "Docs: carried from the design branch" -m "$AGENT"
check "$(held S1)" "3" "the answer and its reopen carried in one session commit: held"

echo "round 1: a Save a session commits releases; a merge, a relay and keel yolo's take do not hold or release wrongly"
git -C "$R" checkout -q -b sessave save
k merge docs/d.md "$T/b.json" --write > "$T/merge.out" 2>&1
has "$R/docs/d.md" "> **Picked.** B — Sam's new Answer, taken in" "the owner's new Save that picks: intake's Picked. line under the reopen"
git -C "$R" commit -qam "Save" -m "$AGENT"
check "$(held S1)" "0" "…a session's checkpoint commit of it releases the hold its reopen started"
printf '{"items": {"D1": "no, none of these after all"}}\n' > "$T/c.json"
k merge docs/d.md "$T/c.json" --write > "$T/merge.out" 2>&1
check "$(grep -c 'no listed option picked —' "$R/docs/d.md")" "2" "a third Save, no pick again: a second reopen after the Picked."
git -C "$R" commit -qam "Save" -m "$AGENT"
check "$(held S1)" "3" "…which holds again"
git -C "$R" checkout -q -b boxed "$NOPICKED"
answer "B"; git -C "$R" commit -qam "builder: the box" -m "$AGENT"
git -C "$R" checkout -q -b side "$NOPICKED"
sed -i.bak 's/· after: S1 · status: not started/· after: S1 · status: not started, measured later/' "$R/docs/d.md" && rm -f "$R/docs/d.md.bak"
git -C "$R" commit -qam "main touches the doc"
git -C "$R" checkout -q boxed; git -C "$R" merge -q --no-ff side -m "Merge side" >/dev/null 2>&1
check "$(held S1)" "3" "a merge after a builder's box edit releases nothing (judged against its own parent, never the owner's)"
git -C "$R" checkout -q -b relayed "$NOPICKED"
answer "Relayed from skipper (manager, 2026-11-03): A, go on"
git -C "$R" commit -qam "Answer: docs/d.md D1 relayed from skipper" -m "Ask-Answered: sk-1"
check "$(held S1)" "3" "a skipper's relayed answer is no owner's new Answer: still held"
cat > "$T/sets.py" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader
sys.argv = ["keel"]
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
k.set_rels = lambda top, ref, rel: {"entry": "docs/d.md", "api": "docs/d.md"}
found, notes = k.held_steps(os.environ["R"], "HEAD", [("docs/e.md", "S1"), ("docs/e.md", "S2")])
print(" | ".join(["%s %s on %s" % (d, s, item) for d, s, item, _ in found] + notes))
PY
printf '%s\n' '# E' '' '## Action plan' '' '- **S1 — a component step** — x · session `worker` · after: entry D1 · status: not started' \
  '- **S2 — another** — x · session `worker` · after: nosuch D1 · status: not started' > "$R/docs/e.md"
git -C "$R" add docs/e.md; git -C "$R" commit -qm "a component" -m "$AGENT"
check "$(KEEL="$B/keel" R="$R" python3 "$T/sets.py" 2>&1)" "docs/e.md S1 on docs/d.md D1 | could not tell: docs/e.md S2's after: nosuch D1 names no file of its set at $(git -C "$R" rev-parse HEAD | cut -c1-12)" \
  "a set's entry D1 is judged in the entry; a slug the set lacks is a note"
git -C "$R" checkout -q -b yolo "$BASE"
sed -i.bak 's/  ➤ Recommended: A/  ➤ Recommended: the one that keeps the cache/' "$R/docs/d.md" && rm -f "$R/docs/d.md.bak"
git -C "$R" commit -qam "a recommendation in words" -m "$AGENT"
k yolo docs/d.md > "$T/yolo.out" 2>&1; check "$?" "0" "keel yolo takes a recommendation that names no letter"
lacks "$R/docs/d.md" "no listed option picked" "…and reopens nothing: its take is the recommendation"
git -C "$R" checkout -q -- docs/d.md

echo "round 2: a relay through merge writes no Picked.; a design pass clears text and hold; the branch's first parents"
git -C "$R" checkout -q -b relay2 save
printf '{"items": {"D1": "Relayed from skipper (manager, 2026-11-03): A, go on"}}\n' > "$T/r.json"
k merge docs/d.md "$T/r.json" --write > "$T/merge.out" 2>&1
lacks "$R/docs/d.md" "> **Picked.**" "a skipper's relayed answer taken in by merge: no Picked. line"
git -C "$R" commit -qam "Answer: docs/d.md D1 relayed from skipper" -m "Ask-Answered: sk-2"
check "$(held S1)" "3" "…and the hold stands"
k parse docs/d.md > "$T/parse.json"
check "$(python3 -c 'import json,sys; i=json.load(open(sys.argv[1]))["items"][0]; print(i["reopened"])' "$T/parse.json")" "True" "…the text stays reopened under a relayed letter"
# S6: a relay is judged closed, so a skipper's record with reasons reads none, and intake reopens it as it reopens any
# none (round 2 of its review: an exemption for a letter-led record dropped holds main had)
git -C "$R" checkout -q -b relay-record "$BASE"
printf '{"items": {"D1": "Relayed from skipper (manager, 2026-11-10): A — land it, though it may need a second round"}}\n' > "$T/r.json"
k merge docs/d.md "$T/r.json" --write > "$T/merge.out" 2>&1
has "$R/docs/d.md" "no listed option picked —" "a skipper's record of a letter, its reasons read none: reopened, as any none (S6 round 2)"
git -C "$R" checkout -q -- docs/d.md
printf '{"items": {"D1": "Relayed from skipper (manager, 2026-11-10): Neither A nor B: a cron job"}}\n' > "$T/r.json"
k merge docs/d.md "$T/r.json" --write > "$T/merge.out" 2>&1
has "$R/docs/d.md" "no listed option picked —" "…a skipper's relay that leads with no letter: reopened, as on main"
git -C "$R" checkout -q -- docs/d.md
git -C "$R" checkout -q -b design-bare save
reply "Design pass." "I did it"
git -C "$R" commit -qam "Docs: a design pass, no trailer" -m "$AGENT"
check "$(held S1)" "0" "a Design pass. reply alone, its trailer dropped as /finish's curation drops it: released (fix round 2, item 10)"
k lint --strict docs/d.md > "$T/lint.out" 2>&1
lacks "$T/lint.out" "pick: none" "…and lint --strict is quiet on it (fix round 2, item 8)"
git -C "$R" checkout -q -b design2 save
reply "Design pass." "the road is a task like any other; the options are rewritten above"
git -C "$R" commit -qam "Docs: the design pass" -m "Design-pass: docs/d.md D1" -m "$AGENT"
check "$(held S1)" "0" "a design pass (its reply and trailer): released"
k parse docs/d.md > "$T/parse.json"
check "$(python3 -c 'import json,sys; i=json.load(open(sys.argv[1]))["items"][0]; print(i["reopened"], i["answered"])' "$T/parse.json")" "False True" "…and the text reads it answered too"
git -C "$R" checkout -q -b fp-build "$BASE"
answer "I do not like any of these"; git -C "$R" commit -qam "the owner's no-pick"
git -C "$R" checkout -q -b fp-side "$BASE"
answer "B"; git -C "$R" commit -qam "the owner's B on another line"
sed -i.bak 's/· after: S1 · status: not started/· after: S1 · status: not started, later/' "$R/docs/d.md" && rm -f "$R/docs/d.md.bak"
git -C "$R" commit -qam "a step edit there"
git -C "$R" checkout -q fp-build; git -C "$R" merge -q --no-ff fp-side -m "Merge side" -X ours >/dev/null 2>&1
check "$(grep -c 'I do not like any of these' "$R/docs/d.md") $(held S1)" "1 3" "a side line's owner pick, merged with this line's no-pick kept: still held"
printf 'Task: revise D1\nDone means: D1 revised; do not run `keel step docs/d.md S1 done` until D1 is answered again\n' > "$T/b5.md"
check "$(k held --brief "$T/b5.md" >/dev/null 2>&1; echo $?)" "0" "a brief that says not to run keel step names no step it builds"

echo "the landing review's second fix round: who releases, what cannot be judged, other shapes of history"
PLUMB="Taken-By: keel sheep pull --plumb"
git -C "$R" checkout -q -b any-viewer "$NOPICKED"
answer "B"; git -C "$R" commit -qam "Keel: docs/d.md — 1 Save from the page, taken in by the lookout" -m "Saved-By: Ana
$PLUMB"
check "$(held S1)" "0" "with keel/owner-viewers unset, any plumbed Save is the owner's (round 4's rule): released"
# the owner's page names (the review loop's item 3: the owner's real Saves carry a short name, never regatta/owner)
mkdir -p "$(cfg_own keel)"; printf 'sam\nsammy\n' > "$(cfg_own keel/owner-viewers)"
git -C "$R" checkout -q -b viewer2 "$NOPICKED"
answer "B"; git -C "$R" commit -qam "Keel: docs/d.md — 1 Save from the page, taken in by the lookout" -m "Saved-By: Sammy
$PLUMB"
check "$(held S1)" "0" "a plumbed Save under any of the owner's listed names: released"
git -C "$R" checkout -q -b collab "$NOPICKED"
answer "B"; git -C "$R" commit -qam "Keel: docs/d.md — 1 Save from the page, taken in by the lookout" -m "Saved-By: Ana
$PLUMB"
check "$(held S1)" "3" "a collaborator's plumbed Save of a letter: still held (item 9)"
git -C "$R" checkout -q -b ownsave "$NOPICKED"
answer "B"; git -C "$R" commit -qam "Keel: docs/d.md — 1 Save from the page, taken in by the lookout" -m "Saved-By: Sam
$PLUMB"
check "$(held S1)" "0" "the owner's plumbed Save of a letter: released"
git -C "$R" checkout -q -b noname "$NOPICKED"
answer "B"; git -C "$R" commit -qam "Keel: docs/d.md — 1 Save from the page, taken in by the lookout" -m "Saved-By: (no name)
$PLUMB"
check "$(held S1)" "3" "a plumbed Save with no viewer's name: still held"
git -C "$R" checkout -q -b collab-picked save
k merge docs/d.md "$T/b.json" --write > "$T/merge.out" 2>&1
git -C "$R" commit -qam "Keel: docs/d.md — 1 Save from the page, taken in by the lookout" -m "Saved-By: Ana
$PLUMB"
check "$(held S1)" "3" "…nor does intake's Picked. line in a collaborator's plumbed Save release it"
cat > "$T/mk.py" <<'PY2'
import os, sys
from importlib.machinery import SourceFileLoader
sys.argv = ["keel"]
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
text = open(os.environ["DOC"]).read()
out, rep = k.merge(text, {"items": {"D1": "B"}, "feedback": ""}, others={"D1"})
print("Picked" in out, rep["reopened"])
PY2
git -C "$R" checkout -q save
check "$(KEEL="$B/keel" DOC="$R/docs/d.md" python3 "$T/mk.py" 2>&1 | tail -4)" "False []" "a collaborator's Save of a letter through merge: no Picked. naming the owner (item 13)"
rm -f "$(cfg_own keel/owner-viewers)"
git -C "$R" checkout -q -b boxed2 save
answer "B"; git -C "$R" commit -qam "builder: the box" -m "$AGENT"
k parse docs/d.md > "$T/parse.json"
check "$(python3 -c 'import json,sys; i=json.load(open(sys.argv[1]))["items"][0]; print(i["reopened"], i["answered"])' "$T/parse.json")" "True False" \
  "a builder's box edit under intake's reopen keeps the text reopened (item 15)"
git -C "$R" checkout -q -b curated "$BASE"
git -C "$R" show boxed2:docs/d.md > "$R/docs/d.md"; git -C "$R" commit -qam "Keel: the S1 build, curated" -m "$AGENT"
check "$(held S1)" "3" "…and its curation into one session commit still holds (item 15)"
git -C "$R" checkout -q -b generic "$BASE"
answer "B"; reply "Reopened." "cannot build B: the API is gone"; reply "Design pass." "options revised"
git -C "$R" commit -qam "a session's reopen, then a design pass" -m "$AGENT"
k parse docs/d.md > "$T/parse.json"
check "$(python3 -c 'import json,sys; i=json.load(open(sys.argv[1]))["items"][0]; print(i["reopened"])' "$T/parse.json")" "False" \
  "a Design pass. after a session's plain Reopened. closes it, as on main (item 9)"
git -C "$R" checkout -q -b dup "$BASE"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("\n## Action plan", "\n- **D1 — the same id again**\n  - A — x\n  - B — y\n\n## Action plan", 1))
PY2
git -C "$R" commit -qam "Docs: a D-id twice" -m "$AGENT"
answer "I don't like any of these options"; git -C "$R" commit -qam "Update d.md"
check "$(held S1)" "4" "the owner's no-pick answer while the doc has a D-id twice: could not judge"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("- **D1 — the same id again**", "- **D2 — the same id again**", 1))
PY2
git -C "$R" commit -qam "builder: renumber the second D1" -m "$AGENT"
check "$(held S1)" "3" "…and a builder's renumbering leaves it held: the owner's answer in the gap starts the hold (item 6)"
k held docs/nosuch.md > "$T/held.out" 2>&1; check "$?" "4" "keel held <a doc absent at the ref>: could not judge (item 7)"
git -C "$R" checkout -q -b unjudged "$NOPICKED"
printf 'Task: build it\nSteps: S1 of docs/missing.md\n' > "$T/b6.md"
k held --brief "$T/b6.md" > "$T/held.out" 2>&1; check "$?" "4" "a doc absent at the ref, in no commit at all: could not judge, exit 4 (item 14; a typo'd or unfetched path, #504's review round)"
check "$(tail -n 1 "$T/held.out" | cut -c1-15)" "could not tell:" "…on its last line"
printf 'Task: build it\nSteps: S1 of docs/d.md.\n' > "$T/b6s.md"
k held --brief "$T/b6s.md" > "$T/held.out" 2>&1; check "$?" "4" "a doc path with a full stop kept: could not judge, never not held (#504's review round)"
# a doc in history but gone from the ref and from every tip (deleted): could not tell, as item 14 made it
git -C "$R" show "$NOPICKED:docs/d.md" > "$R/docs/gone.md"; git -C "$R" add docs/gone.md; git -C "$R" commit -qm "a design once" -m "$AGENT"
git -C "$R" rm -q docs/gone.md; git -C "$R" commit -qm "and removed" -m "$AGENT"
printf 'Task: build it\nSteps: S1 of docs/gone.md\n' > "$T/b6g.md"
k held --brief "$T/b6g.md" > "$T/held.out" 2>&1; check "$?" "4" "a doc in history, absent at the ref and on every tip: could not judge, exit 4 (item 14)"
check "$(tail -n 1 "$T/held.out" | cut -c1-15)" "could not tell:" "…on its last line"
printf 'Task: build it\nSteps: S9 of docs/d.md\n' > "$T/b7.md"
k held --brief "$T/b7.md" > "$T/held.out" 2>&1; check "$?" "4" "a step the doc lacks: could not judge, exit 4 (item 14)"
has "$T/held.out" "docs/d.md has no step S9" "…naming it"
git -C "$R" checkout -q -b treed "$BASE"
mkdir -p "$R/docs/t.md"; echo x > "$R/docs/t.md/x"; git -C "$R" add -A; git -C "$R" commit -qm "a folder of that name once" -m "$AGENT"
git -C "$R" rm -rq docs/t.md; git -C "$R" show "$NOPICKED:docs/d.md" > "$R/docs/t.md"
git -C "$R" add -A; git -C "$R" commit -qm "the owner's no-pick answer, in the file that replaced it"
k held docs/t.md S1 > "$T/held.out" 2>&1; check "$?" "3" "a path that was a folder at an older commit: every later version read in place (item 12)"
git -C "$R" checkout -q -b wtbase "$BASE"
git -C "$R" worktree add -q "$T/wt-design" -b design-x "$NOPICKED"
printf 'Task: build it\nSteps: S1 of %s/docs/d.md\n' "$T/wt-design" > "$T/b8.md"
k held --brief "$T/b8.md" --ref "$BASE" > "$T/held.out" 2>&1; check "$?" "3" "a doc named by another worktree's path: judged at that worktree's HEAD too (item 13)"
k held --brief "$T/b1.md" --ref "$BASE" > "$T/held.out" 2>&1; check "$?" "0" "…while the same doc named relatively reads at the ref alone"
git -C "$R" checkout -q -b newstep "$BASE"
printf '%s\n' '- **S3 — new on the branch** — x · session `worker` · after: D1 · status: not started' >> "$R/docs/d.md"
git -C "$R" commit -qam "a step only on this branch" -m "$AGENT"
git -C "$R" worktree add -q --detach "$T/wt-old" "$BASE"
printf 'Task: build it\nSteps: S3 of %s/docs/d.md\n' "$T/wt-old" > "$T/b9.md"
k held --brief "$T/b9.md" > "$T/held.out" 2>&1; check "$?" "0" "a doc named by an older checkout's path: a step new on the branch is judged here, never refused (item 4)"
# round 2 of the review loop: the other worktree's HEAD is the newer word only where it holds the ref's last change
git -C "$R" checkout -q -b mainline "$NOPICKED"
git -C "$R" worktree add -q "$T/wt-rel" -b released "$NOPICKED"
(cd "$T/wt-rel" && python3 - docs/d.md <<'PY2'
import re, sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  B\n", s, count=1))
PY2
)
git -C "$T/wt-rel" commit -qam "the owner's new Answer on the branch"
echo x > "$R/unrelated.txt"; git -C "$R" add unrelated.txt; git -C "$R" commit -qm "main moves on" -m "$AGENT"
printf 'Task: build it\nSteps: S1 of %s/docs/d.md\n' "$R" > "$T/b10.md"
(python3 "$B/keel" held --repo "$T/wt-rel" --ref HEAD --brief "$T/b10.md") > "$T/held.out" 2>&1
check "$?" "0" "a doc named by the main checkout's path, main moved on: its stale hold never beats the branch's release (round 2, b)"
git -C "$R" checkout -q -b nodoc "$BASE"
git -C "$R" worktree add -q "$T/wt-new" -b design-new "$BASE"
(cd "$T/wt-new" && python3 - docs/d.md docs/new.md <<'PY2'
import re, sys
s = open(sys.argv[1]).read()
open(sys.argv[2], "w").write(re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  B\n", s, count=1))
PY2
)
git -C "$T/wt-new" add docs/new.md; git -C "$T/wt-new" commit -qm "a new design, the owner's B in it"
printf 'Task: build it\nSteps: S1 of %s/docs/new.md\n' "$T/wt-new" > "$T/b11.md"
k held --brief "$T/b11.md" > "$T/held.out" 2>&1
check "$?" "0" "a doc only on another worktree's branch, judged clean there: the ref's could-not-tell stands aside (round 2, a)"
# the landing review (2026-11-05): the ref reads clean, the other worktree's newer version does not: could not tell
git -C "$R" checkout -q -b dupwt "$BASE"
git -C "$R" worktree add -q "$T/wt-dup" -b design-dup "$BASE"
(cd "$T/wt-dup" && python3 - docs/d.md <<'PY2'
import re, sys
p = sys.argv[1]; s = open(p).read()
s = re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  none of these, a third road\n", s, count=1)
open(p, "w").write(s.replace("\n## Action plan", "\n- **D1 — the same id again**\n  - A — x\n  - B — y\n\n## Action plan", 1))
PY2
)
git -C "$T/wt-dup" commit -qam "Update d.md"
printf 'Task: build it\nSteps: S1 of %s/docs/d.md\n' "$T/wt-dup" > "$T/b12.md"
k held --brief "$T/b12.md" --ref "$BASE" > "$T/held.out" 2>&1
check "$?" "4" "the ref clean, the other worktree's newer version unreadable: could not judge, never not held (the landing review)"
# a log that cannot read the doc's history is could not tell, never not held (round 2, item 8)
G="$T/gone"; git init -q "$G"; mkdir -p "$G/docs"; git -C "$R" show "$NOPICKED:docs/d.md" > "$G/docs/d.md"
git -C "$G" add -A; git -C "$G" commit -qm "the owner's no-pick"; echo y > "$G/other.txt"; git -C "$G" add -A; git -C "$G" commit -qm two -m "$AGENT"
first_tree=$(git -C "$G" rev-parse HEAD~1^{tree}); rm -f "$G/.git/objects/${first_tree:0:2}/${first_tree:2}"
(cd "$G" && python3 "$B/keel" held docs/d.md S1) > "$T/held.out" 2>&1; check "$?" "4" "a history git cannot read: could not judge, never not held (round 2)"
# a comments-only plumbed take-in, with the owner's page names set: no Saved-By, the owner's comments (round 2)
mkdir -p "$(cfg_own keel)"; printf 'sam\n' > "$(cfg_own keel/owner-viewers)"
git -C "$R" checkout -q -b comments "$NOPICKED"
answer "B"; git -C "$R" commit -qam "Keel: docs/d.md — 1 thread, taken in by the lookout" -m "$PLUMB"
check "$(held S1)" "0" "a plumbed take-in of the owner's page comments (no Saved-By): the owner's, released"
rm -f "$(cfg_own keel/owner-viewers)"
# round 3 of the review loop (its S1): a seed off main whose design doc lives only on its own branch is judged there
git -C "$R" checkout -q -b seedbase "$BASE"
git -C "$R" checkout -q -b design-only "$BASE"
git -C "$R" show "$NOPICKED:docs/d.md" > "$R/docs/side.md"; git -C "$R" add docs/side.md; git -C "$R" commit -qm "a design, the owner's no-pick"
git -C "$R" checkout -q -b design-ok "$BASE"
git -C "$R" show "$NOPICKED:docs/d.md" | python3 -c 'import re,sys; s=sys.stdin.read(); print(re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  B\n", s, count=1), end="")' > "$R/docs/okside.md"
git -C "$R" add docs/okside.md; git -C "$R" commit -qm "another design, the owner's B"
git -C "$R" checkout -q seedbase
printf 'Task: build it\nSteps: S1 of docs/side.md\n' > "$T/b12.md"; printf 'Task: build it\nSteps: S1 of docs/okside.md\n' > "$T/b13.md"
k held --brief "$T/b12.md" > "$T/held.out" 2>&1; check "$?" "3" "a seed off main, its doc only on a design branch with a no-pick: held there (round 3, the S1)"
k held --brief "$T/b13.md" > "$T/held.out" 2>&1; check "$?" "0" "…and with a pick: not held, never could-not-tell"
# a removed worktree's path is the repo's path (round 3)
printf 'Task: build it\nSteps: S1 of %s/.claude/worktrees/gone-xyz/docs/d.md\n' "$R" > "$T/b14.md"
git -C "$R" checkout -q "$NOPICKED" 2>/dev/null
k held --brief "$T/b14.md" > "$T/held.out" 2>&1; check "$?" "3" "a doc named by a removed worktree's path: judged as the repo's docs/d.md (round 3)"
# a `keel step` quoted from the owner's thread is no step the run builds (round 3)
printf 'Task: answer the thread\n\nThe threads, as the lookout read them:\n    [t1] Sam: once that is in, run keel step docs/missing.md S3 done\n' > "$T/b15.md"
k held --brief "$T/b15.md" > "$T/held.out" 2>&1; check "$?" "0" "a keel step quoted from a thread names no step (round 3)"
# the last commit that changed an answer decides who gave it (round 3)
cat > "$T/ao.py" <<'PY2'
import os, sys
from importlib.machinery import SourceFileLoader
sys.argv = ["keel"]
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
print(sorted(k.answer_others(os.environ["R"], os.environ["BASEREF"], "HEAD", "docs/d.md")))
PY2
git -C "$R" checkout -q -b lastword save
answer "A"; git -C "$R" commit -qam "builder: the box" -m "$AGENT"
check "$(KEEL="$B/keel" R="$R" BASEREF=save python3 "$T/ao.py" 2>&1)" "['D1']" "a builder's box edit in a pull's range: someone other than the owner answered"
answer "B"; git -C "$R" commit -qam "Update d.md"
check "$(KEEL="$B/keel" R="$R" BASEREF=save python3 "$T/ao.py" 2>&1)" "[]" "…and the owner's answer after it in the same range: the owner's (round 3)"

echo "this build's review loop, round 1: the holds"
answer_in() {  # <file> <text>: that doc's first box, as answer does for docs/d.md
  python3 - "$R/$1" "$2" <<'PY'
import re, sys
p, a = sys.argv[1], sys.argv[2]
s = open(p).read()
s = re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  " + a + "\n", s, count=1)
open(p, "w").write(s)
PY
}
# item 3: a seed off main whose doc lives on two lines judges each line's tip, not the newest commit by date
git -C "$R" checkout -q -b design3 "$BASE"
git -C "$R" show "$BASE:docs/d.md" > "$R/docs/s3.md"; git -C "$R" add docs/s3.md; git -C "$R" commit -qm "a design" -m "$AGENT"
FORK3=$(git -C "$R" rev-parse HEAD)
answer_in docs/s3.md "I don't like any of these options"; git -C "$R" commit -qam "the owner's no-pick"
NONE3=$(git -C "$R" rev-parse HEAD)
git -C "$R" checkout -q -b sib3 "$FORK3"
sed -i.bak 's/· after: S1 · status: not started/· after: S1 · status: not started, later/' "$R/docs/s3.md" && rm -f "$R/docs/s3.md.bak"
GIT_COMMITTER_DATE=2030-01-01T00:00:00 GIT_AUTHOR_DATE=2030-01-01T00:00:00 git -C "$R" commit -qam "a sibling's step edit, later by date" -m "$AGENT"
git -C "$R" checkout -q seedbase
printf 'Task: build it\nSteps: S1 of docs/s3.md\n' > "$T/b16.md"
k held --brief "$T/b16.md" > "$T/held.out" 2>&1; check "$?" "3" "a sibling line newer by date, without the owner's no-pick: still held on the design line (item 3)"
git -C "$R" checkout -q design3; answer_in docs/s3.md "B"; git -C "$R" commit -qam "the owner's B"
git -C "$R" checkout -q -b sib3b "$NONE3"
sed -i.bak 's/· after: S1 · status: not started/· after: S1 · status: not started, later/' "$R/docs/s3.md" && rm -f "$R/docs/s3.md.bak"
GIT_COMMITTER_DATE=2030-01-02T00:00:00 GIT_AUTHOR_DATE=2030-01-02T00:00:00 git -C "$R" commit -qam "a sibling forked at the no-pick" -m "$AGENT"
git -C "$R" checkout -q seedbase
k held --brief "$T/b16.md" > "$T/held.out" 2>&1; check "$?" "0" "…and a sibling forked before the owner's B no longer holds what the design line released"
git -C "$R" branch -q -D sib3 sib3b design3
# item 11: the owner's no-pick that arrived with no reopen written (a plain fast-forward), then a Save's B: Picked., released
git -C "$R" checkout -q -b ff11 "$BASE"
answer "I don't like any of these options"; git -C "$R" commit -qam "Update d.md"
check "$(held S1)" "3" "the owner's no-pick, fast-forwarded in with no reopen: held"
k merge docs/d.md "$T/b.json" --write > "$T/merge.out" 2>&1; has "$R/docs/d.md" "> **Picked.** B" "…the Save's B writes Picked. though no reopen was written (item 11)"
git -C "$R" commit -qam "checkpoint" -m "$AGENT"
check "$(held S1)" "0" "…and the session's commit of it releases the step"
# item 13: a box a builder rewrote under the reopen: the held line says the owner writes it again in other words
git -C "$R" checkout -q boxed2
check "$(held S1)" "3" "a builder's box under the reopen: still held"
has "$T/held.out" '"B, confirmed"' "…and the line tells the owner the box's B was not their take-in (item 13)"
# item 14: a builder's box edit beside a version that does not read is someone else's answer, never nobody's
git -C "$R" checkout -q -b ao14 save
python3 - "$R/docs/d.md" <<'PY2'
import re, sys
p = sys.argv[1]; s = open(p).read()
s = re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  A\n", s, count=1)
open(p, "w").write(s.replace("\n## Action plan", "\n- **D1 — the same id again**\n  - A — x\n  - B — y\n\n## Action plan", 1))
PY2
git -C "$R" commit -qam "builder: the box, and a D-id twice" -m "$AGENT"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("\n- **D1 — the same id again**\n  - A — x\n  - B — y\n", "", 1))
PY2
git -C "$R" commit -qam "builder: the D-id fixed" -m "$AGENT"
check "$(KEEL="$B/keel" R="$R" BASEREF=save python3 "$T/ao.py" 2>&1)" "['D1']" "a builder's box edit beside a version that does not read: someone else's answer (item 14)"
# items 12 and 16: intake's line goes before a code fence, never into it; a take-in with another viewer's Save writes
# no Picked. for a comment thread's item either
cat > "$T/fence.py" <<'PY2'
import os, sys
from importlib.machinery import SourceFileLoader
sys.argv = ["keel"]
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
text = open(os.environ["DOC"]).read().replace("\n## Action plan", "\n  ```bash\n  # note\n  keel pull\n  ```\n\n## Action plan", 1)
out, rep = k.merge(text, {"items": {"D1": "neither of these"}, "feedback": ""})
lines = out.split("\n")
fences = [i for i, l in enumerate(lines) if l.strip().startswith("```")]
print(rep["reopened"], next(i for i, l in enumerate(lines) if "**Reopened.**" in l) > fences[1])
# round 2: a Design pass after the fence, then the owner's second no-pick: the new reopen goes after it, and binds
text2 = "\n".join(l + ("\n\n  > **Design pass.** options revised" if "**Reopened.**" in l else "") for l in out.split("\n"))
text2 = text2.replace("  neither of these\n", "  B\n", 1)
out3, rep3 = k.merge(text2, {"items": {"D1": "still none of these"}, "feedback": ""})
l3, i3, _ = k.parse(out3)
print(rep3["reopened"], k.intake_state(i3[0], l3)[1], k.reopened(i3[0], l3))
print(sorted(k.takein_others({"items": {"D1": "B", "D2": "x"}}, {"D2"}, {"D2"})), sorted(k.takein_others({"items": {"D1": "B"}}, {"D1"}, set())))
PY2
git -C "$R" checkout -q "$BASE" 2>/dev/null
KEEL="$B/keel" DOC="$R/docs/d.md" python3 "$T/fence.py" > "$T/fence.out" 2>&1
check "$(head -1 "$T/fence.out")" "['D1'] True" "intake's reopen goes after a code fence in the item's region, never into it (item 12; round 2)"
check "$(sed -n 2p "$T/fence.out")" "['D1'] reopen True" "…and a second no-pick after a Design pass past the fence: reopened again (round 2)"
check "$(sed -n 3p "$T/fence.out")" "['D1', 'D2'] []" "a take-in with another viewer's Save: no Picked. for any item, a thread's included (item 16)"

echo "this build's review loop, round 2: the holds"
# item 8: a tip whose doc does not read keeps its could-not-tell, whatever a stale sibling line says
git -C "$R" checkout -q -b design8 "$BASE"
git -C "$R" show "$BASE:docs/d.md" > "$R/docs/s8.md"; git -C "$R" add docs/s8.md; git -C "$R" commit -qm "a design" -m "$AGENT"
FORK8=$(git -C "$R" rev-parse HEAD)
answer_in docs/s8.md "I don't like any of these options"; git -C "$R" commit -qam "the owner's no-pick"
python3 - "$R/docs/s8.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("\n## Action plan", "\n- **D1 — the same id again**\n  - A — x\n  - B — y\n\n## Action plan", 1))
PY2
git -C "$R" commit -qam "builder: a D-id twice" -m "$AGENT"
git -C "$R" checkout -q -b sib8 "$FORK8"
sed -i.bak 's/· after: S1 · status: not started/· after: S1 · status: not started, later/' "$R/docs/s8.md" && rm -f "$R/docs/s8.md.bak"
git -C "$R" commit -qam "a sibling's step edit" -m "$AGENT"
git -C "$R" checkout -q seedbase
printf 'Task: build it\nSteps: S1 of docs/s8.md\n' > "$T/b17.md"
k held --brief "$T/b17.md" > "$T/held.out" 2>&1; check "$?" "4" "a design line whose doc does not read, beside a stale sibling that judges clean: could not tell (round 2)"
git -C "$R" branch -q -D design8 sib8
# item 9: the owner's B that came in by a plain fast-forward after intake's reopen: keel pull's intake writes Picked.
git -C "$R" checkout -q -b rp9 "$BASE"
answer "I don't like any of these options"; git -C "$R" commit -qam "Update d.md"
k merge docs/d.md "$T/none.json" --write > "$T/merge.out" 2>&1; git -C "$R" commit -qam "checkpoint: intake's reopen" -m "$AGENT"
answer "B"; git -C "$R" commit -qam "Update d.md"
cat > "$T/rp.py" <<'PY2'
import os, sys
from pathlib import Path
from importlib.machinery import SourceFileLoader
sys.argv = ["keel"]
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
r = Path(os.environ["R"]); k.released_picks(r, "docs/d.md", r / "docs/d.md")
lines, items, _ = k.parse((r / "docs/d.md").read_text())
print(k.reopened(items[0], lines))
PY2
check "$(held S1) $(KEEL="$B/keel" R="$R" python3 "$T/rp.py" 2>&1 | tail -1)" "0 False" "the owner's B fast-forwarded in after the reopen: released in git, and intake's Picked. clears the text (round 2)"
has "$R/docs/d.md" "> **Picked.** B" "…written under the item"
git -C "$R" checkout -q -- docs/d.md
# the finish review: the owner's no-pick fast-forwarded in, never reopened: the "nothing new" road's intake writes the reopen
git -C "$R" checkout -q -b rp13 "$BASE"
answer "I don't like any of these options"; git -C "$R" commit -qam "Update d.md"
check "$(held S1) $(KEEL="$B/keel" R="$R" python3 "$T/rp.py" 2>&1 | tail -1)" "3 True" "the owner's no-pick fast-forwarded in with no reopen: held, and intake writes the reopen into the text"
has "$R/docs/d.md" "> **Reopened.** no listed option picked" "…under the item"
git -C "$R" checkout -q -- docs/d.md
# item 16: the owner's no-pick in a gap, then a builder's renumbering that sets a letter: held
git -C "$R" checkout -q -b g16 "$BASE"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("\n## Action plan", "\n- **D1 — the same id again**\n  - A — x\n  - B — y\n\n## Action plan", 1))
PY2
git -C "$R" commit -qam "Docs: a D-id twice" -m "$AGENT"
answer "none of these, a third road"; git -C "$R" commit -qam "Update d.md"
python3 - "$R/docs/d.md" <<'PY2'
import re, sys
p = sys.argv[1]; s = open(p).read()
s = s.replace("\n- **D1 — the same id again**\n  - A — x\n  - B — y\n", "\n- **D2 — the same id again**\n  - A — x\n  - B — y\n", 1)
open(p, "w").write(re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  B — another road\n", s, count=1))
PY2
git -C "$R" commit -qam "builder: renumbered, the box set" -m "$AGENT"
check "$(held S1)" "3" "the owner's no-pick in a gap, then a builder's renumbering that sets a letter: still held (round 2)"
# item 17: `after: entry D1` in a doc of no set is its own D1
git -C "$R" checkout -q -b e17 "$BASE"
sed 's/· after: D1 · status: not started/· after: entry D1 · status: not started/' "$R/docs/d.md" > "$R/docs/e17.md"
git -C "$R" add docs/e17.md; git -C "$R" commit -qm "a standalone design" -m "$AGENT"
answer_in docs/e17.md "I don't like any of these options"; git -C "$R" commit -qam "the owner's no-pick"
k held docs/e17.md S1 > "$T/held.out" 2>&1; check "$?" "3" "after: entry D1 in a doc of no set: judged as its own D1, held (round 2)"
# item 22: a take-in with another viewer's Save that changed nothing still writes no Picked.
cat > "$T/to.py" <<'PY2'
import os, sys
from importlib.machinery import SourceFileLoader
sys.argv = ["keel"]
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
print(sorted(k.takein_others({"items": {"D1": "B"}}, set(), True)))
PY2
check "$(KEEL="$B/keel" python3 "$T/to.py" 2>&1)" "['D1']" "a take-in whose other viewer's Save changed nothing: no Picked. (round 2)"

echo "this build's review loop, round 3: the holds"
# item 9: the owner's real picks made while the doc did not read are the owner's, never held
git -C "$R" checkout -q -b g9 "$BASE"
python3 - "$R/docs/d.md" <<'PY2'
import re, sys
p = sys.argv[1]; s = open(p).read()
s = re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  B\n", s, count=1)
open(p, "w").write(s.replace("\n## Action plan", "\n- **D1 — the same id again**\n  - A — x\n  - B — y\n\n## Action plan", 1))
PY2
git -C "$R" commit -qam "Update d.md"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("\n- **D1 — the same id again**\n", "\n- **D2 — the same id again**\n", 1))
PY2
git -C "$R" commit -qam "builder: renumbered" -m "$AGENT"
check "$(held S1)" "0" "the owner's B in a gap, then a builder's renumbering that keeps it: the owner's, not held (round 3)"
# the landing review (2026-11-05): the gap's boxes are matched by item title, never as one set across boxes — a
# builder's renumbering that sets the no-pick box to another box's words leaves it held
git -C "$R" checkout -q -b g18 "$BASE"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("\n## Action plan", "\n- **D1 — the same id again**\n  - A — x\n  - B — y\n\n  ➤ Answer:\n\n## Action plan", 1))
PY2
git -C "$R" commit -qam "Docs: a D-id twice, each with a box" -m "$AGENT"
python3 - "$R/docs/d.md" <<'PY2'
import re, sys
p = sys.argv[1]; s = open(p).read()
s = re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  none of these, a third road\n", s, count=1)
open(p, "w").write(s.replace("  - B — y\n\n  ➤ Answer:\n", "  - B — y\n\n  ➤ Answer:\n  B\n", 1))
PY2
git -C "$R" commit -qam "Update d.md"
python3 - "$R/docs/d.md" <<'PY2'
import re, sys
p = sys.argv[1]; s = open(p).read()
s = s.replace("\n- **D1 — the same id again**\n", "\n- **D2 — the same id again**\n", 1)
open(p, "w").write(re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  B\n", s, count=1))
PY2
git -C "$R" commit -qam "builder: renumbered, D1's box set to the other box's words" -m "$AGENT"
check "$(held S1)" "3" "the owner's no-pick in a gap, a builder's renumbering that sets it to another box's words: held (the landing review)"
# item 10: released_picks credits the owner only with the owner's answer, never a builder's later box edit
git -C "$R" checkout -q -b rp10 rp9
git -C "$R" checkout -q -- docs/d.md 2>/dev/null
answer "A"; git -C "$R" commit -qam "builder: the box" -m "$AGENT"
KEEL="$B/keel" R="$R" python3 "$T/rp.py" > /dev/null 2>&1
lacks "$R/docs/d.md" "> **Picked.** A" "a builder's box edit after the owner's B: released_picks writes no Picked. naming the owner (round 3)"
git -C "$R" checkout -q -- docs/d.md
# item 8: the fence mask is the core's CommonMark reading: an inner fence line of a longer fence is content
cat > "$T/nest.py" <<'PY2'
import os, sys
from importlib.machinery import SourceFileLoader
sys.argv = ["keel"]
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
text = open(os.environ["DOC"]).read()
text = text.replace("  ➤ Answer:\n", "  ➤ Answer:\n  B\n", 1).replace("\n## Action plan", "\n  ````markdown\n  ```\n  > **Reopened.** no listed option picked — an example\n  ```\n  ````\n\n## Action plan", 1)
lines, items, _ = k.parse(text)
print(k.reopened(items[0], lines), k.intake_state(items[0], lines)[1])
PY2
git -C "$R" checkout -q "$BASE" 2>/dev/null
check "$(KEEL="$B/keel" DOC="$R/docs/d.md" python3 "$T/nest.py" 2>&1)" "False None" "an example of intake's line inside a nested fence: no phantom reopen (round 3)"

echo "keel pull: an unchanged pull preserves Void retirement"
python3 - "$B/keel" "$T/pull-void" <<'PY'
import contextlib
import io
from importlib.machinery import SourceFileLoader
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

k = SourceFileLoader("pull_void_keel", sys.argv[1]).load_module()
root = Path(sys.argv[2])
base = ("# Retired choice\n\n- **D1 — Which road?**\n  - A — one\n  - B — two\n\n"
        "  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer: neither option\n\n"
        "> **Reopened.** no listed option picked — answer again.\n\n")
void = "> **Void.** No longer needed.\n"
for name, reply, retired in (
    ("void", void, True),
    ("done-void", "> **Done.** Retired.\n" + void, True),
    ("condition-void", void, True),
    ("done", "> **Done.** Built.\n", False),
    ("revised", "> **Revised.** Built.\n", False),
    ("applied", "> **Applied.** Built.\n", False),
    ("later-reopen", void + "> **Reopened.** no listed option picked — answer again.\n", False),
    ("fenced-void", "```md\n" + void + "```\n", False),
    ("orphan-void", "---\n\n" + void, False),
    ("catchup-retired", void, True),
    ("catchup-new-answer", void, False),
    ("fastforward-new-answer", void, False),
    ("deleted-reopen-new-answer", void, False),
    ("renewed-void-new-answer", void, True),
    ("working-void", void, True),
    ("design-void", "> **Design pass.** Options revised.\n" + void, True),
    ("picked-void", "> **Picked.** B, the owner's new answer.\n" + void, True),
):
    top = root / name
    p = top / "docs/d.md"
    p.parent.mkdir(parents=True)

    def git(*args):
        return subprocess.run(["git", "-C", str(top), *args], check=True, capture_output=True, text=True)

    git("init", "-q")
    git("remote", "add", "origin", "https://github.com/owner/pull-void.git")
    text = base.replace("neither option", "B - keep a note") if name == "condition-void" else base
    start = None
    if name.startswith("catchup"):
        p.write_text(text[:text.index("> **Reopened.**")].replace("neither option", ""))
        git("add", ".")
        git("commit", "-qm", "design: empty answer", "-m", "Co-Authored-By: Claude <noreply@anthropic.com>")
        start = git("rev-parse", "HEAD").stdout.strip()
    p.write_text(text)
    git("add", ".")
    git("commit", "-qm", "intake: reopen", "-m", "Co-Authored-By: Claude <noreply@anthropic.com>")
    released_case = name in ("design-void", "picked-void")
    incoming_text = (text + reply).replace("neither option", "B") if name == "picked-void" else text + reply
    if released_case:
        incoming_text += "\n## Action plan\n\n- **S1 — Build it** · session `worker` · after: D1 · status: not started\n"
    p.write_text(incoming_text)
    if name != "working-void":
        git("commit", "-qam", "builder: reply", "-m", "Co-Authored-By: Claude <noreply@anthropic.com>")
    newer = name.endswith("new-answer")
    if newer:
        p.write_text(p.read_text().replace("neither option", "Still neither option, redesign this."))
        git("commit", "-qam", "owner: a new no-pick answer")
        answer_sha = git("rev-parse", "HEAD").stdout.strip()
    deleted = name in ("deleted-reopen-new-answer", "renewed-void-new-answer")
    if deleted:
        p.write_text("\n".join(line for line in p.read_text().split("\n") if not line.startswith("> **Reopened.**")))
        if retired:
            p.write_text(p.read_text() + "\n" + void)
        git("commit", "-qam", "builder: remove earlier reopen", "-m", "Co-Authored-By: Claude <noreply@anthropic.com>")
    branch = git("branch", "--show-current").stdout.strip()
    git("update-ref", "refs/remotes/origin/" + branch, "HEAD")
    # The history hold still exists; pull must respect retirement in the reply region.
    releases = {}
    holds = k.nopick_holds(top, "HEAD", "docs/d.md", released=releases)
    assert set(holds) == (set() if released_case else {"D1"}), (name, holds)
    if released_case:
        assert releases == {"D1": git("rev-parse", "HEAD").stdout.strip()}, (name, releases)
        assert k.held_steps(top, "HEAD", [("docs/d.md", "S1")]) == ([], []), name
    if newer:
        assert holds["D1"] == answer_sha, name
    if name == "condition-void":
        assert k.condition_state(k.parse(p.read_text())[1][0]) is not None
        assert k.unowned_answers(top, "docs/d.md", p.read_text()) == set()
    incoming = p.read_bytes()
    if start:
        git("reset", "--hard", start)
    real_git = k.git

    def local_git(top, *args, **kwargs):
        # Model the checkout move locally, with no fetch, merge, rebase or remote writes.
        if args[:3] == ("merge", "-q", "--ff-only"):
            return git("reset", "--hard", args[3])
        return real_git(top, *args, **kwargs)

    output = io.StringIO()
    # Keep network and fleet work out; exercise the real pull and history reader on both arrival paths.
    with patch.object(k, "fetch", return_value=None), patch.object(k, "wake_answer_park"), \
            patch.object(k, "git", side_effect=local_git), patch.object(k, "judge_conditions") as judge, \
            patch.object(Path, "write_text", autospec=True, side_effect=Path.write_text) as write, \
            contextlib.redirect_stdout(output):
        assert k.pull(p) == 0, name
    reopens = newer and not retired
    assert write.call_count == int(reopens), (name, write.call_args_list)
    assert judge.call_count == int(bool(start and newer)), (name, judge.call_args_list)
    assert ("fast-forwarded" if start else "nothing new on GitHub") in output.getvalue(), (name, output.getvalue())
    if reopens:
        assert p.read_text().count("**Reopened.**") == 2 - int(deleted), name
        assert p.read_text().rfind("**Reopened.**") > p.read_text().rfind("**Void.**"), name
    else:
        assert p.read_bytes() == incoming, name
    lines, items, _ = k.parse(p.read_text())
    assert (k.answered(items[0], lines), k.reopened(items[0], lines)) == (retired, not retired), name
    assert any(Path(row["path"]) == p for row in k.open_memos(top.parent)) != retired, name
    assert bool(git("status", "--porcelain").stdout) == (reopens or name == "working-void"), name
print("Pull: retirement ordering, local Void, reply deletion and history releases passed")
PY
check "$?" 0 "keel pull: Void ordering, local retirement and history release controls"

echo "keel pull: Void and the owner's later answer, a gap, a reworded Void, the rebase road (the finish review)"
python3 - "$B/keel" "$T/void-review" <<'PY'
import contextlib
import io
from importlib.machinery import SourceFileLoader
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

k = SourceFileLoader("void_review_keel", sys.argv[1]).load_module()
root = Path(sys.argv[2])
AGENT = "Co-Authored-By: Claude <noreply@anthropic.com>"
head = "# Retired choice\n\n- **D1 — Which road?**\n  - A — one\n  - B — two\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n"
reopen = "> **Reopened.** no listed option picked — answer again.\n"
void = "> **Void.** No longer needed.\n"


def doc(answer, *replies, dup=False):
    return head + "  ➤ Answer: %s\n\n" % answer + "".join(r + "\n" for r in replies) + (
        "- **D1 — Again?**\n  - A — one\n\n  ➤ Answer:\n" if dup else "")


def repo(name, versions):
    top = root / name
    (top / "docs").mkdir(parents=True)
    p = top / "docs/d.md"

    def git(*args):
        return subprocess.run(["git", "-C", str(top), *args], check=True, capture_output=True, text=True)

    git("init", "-q")
    git("remote", "add", "origin", "https://github.com/owner/void-review.git")
    for text, agent in versions:
        p.write_text(text)
        git("add", ".")
        git("commit", "-qm", "step", *(["-m", AGENT] if agent else []))
    return top, p, git


def state(p):
    lines, items, _ = k.parse(p.read_text())
    return k.answered(items[0], lines), k.reopened(items[0], lines)


# 1. intake reopen, a session's Void, then the owner's letter by a plain fast-forward: intake's Picked. is written
top, p, git = repo("extff", [(doc(""), True), (doc("neither option"), False), (doc("neither option", reopen), True),
                             (doc("neither option", reopen, void), True), (doc("B", reopen, void), False)])
out = io.StringIO()
with contextlib.redirect_stdout(out):
    k.released_picks(top, "docs/d.md", p)
assert "**Picked.** B" in p.read_text() and "picked: D1" in out.getvalue(), (p.read_text(), out.getvalue())
assert state(p) == (True, False)

# 2. a version that does not read after the Void, then its fix: an unchanged pull rewrites nothing
top, p, git = repo("gap", [(doc(""), True), (doc("neither option"), False), (doc("neither option", reopen), True),
                           (doc("neither option", reopen, void), True),
                           (doc("neither option", reopen, void, dup=True), True),
                           (doc("neither option", reopen, void), True)])
retired = {}
k.nopick_holds(top, "HEAD", "docs/d.md", retired=retired)
assert retired == {"D1": "neither option"}, retired
before = p.read_bytes()
with contextlib.redirect_stdout(io.StringIO()):
    k.released_picks(top, "docs/d.md", p)
assert p.read_bytes() == before and state(p) == (True, False)

# 3. a reworded old Void beside the owner's newer no-pick answer retires nothing
top, p, git = repo("reword", [(doc(""), True), (doc("neither option"), False), (doc("neither option", reopen), True),
                              (doc("neither option", reopen, void), True),
                              (doc("still neither, redesign", reopen, void), False),
                              (doc("still neither, redesign", reopen, void.replace("needed", "wanted")), True)])
retired = {}
k.nopick_holds(top, "HEAD", "docs/d.md", retired=retired)
assert retired == {}, retired
with contextlib.redirect_stdout(io.StringIO()):
    k.released_picks(top, "docs/d.md", p)
assert state(p) == (False, True), p.read_text()

# 4. the rebase road: a local unpushed Void does not retire the owner's newer answer from GitHub
top, p, git = repo("rebase", [(doc(""), True), (doc("neither option"), False), (doc("neither option", reopen), True)])
base = git("rev-parse", "HEAD").stdout.strip()
branch = git("branch", "--show-current").stdout.strip()
p.write_text(doc("still neither, redesign", reopen))
git("commit", "-qam", "owner: a new no-pick answer")
git("update-ref", "refs/remotes/origin/" + branch, "HEAD")
git("reset", "-q", "--hard", base)
(top / "docs/other.md").write_text("x\n")
p.write_text(doc("neither option", reopen) + "\n- **D2 — Later?**\n  - A — one\n\n  ➤ Answer:\n\n" + void)
git("add", ".")
git("commit", "-qm", "session: a Void of its own", "-m", AGENT)
p.write_text(doc("neither option", reopen, void))
git("commit", "-qam", "session: the Void under D1", "-m", AGENT)
out = io.StringIO()
with patch.object(k, "fetch", return_value=None), patch.object(k, "wake_answer_park"), \
        patch.object(k, "judge_conditions", return_value=None), contextlib.redirect_stdout(out):
    k.pull(p)
assert "rebased" in out.getvalue(), out.getvalue()
text = p.read_text()
assert "still neither, redesign" in text and text.rfind("**Reopened.**") > text.rfind("**Void.**"), (text, out.getvalue())
assert state(p) == (False, True)

# 5. a history that does not read during pull fails toward intake: the changed no-pick answer is reopened
top, p, git = repo("stop", [(doc(""), True), (doc("neither option", reopen, void), True)])
base = git("rev-parse", "HEAD").stdout.strip()
branch = git("branch", "--show-current").stdout.strip()
p.write_text(doc("still neither, redesign", reopen, void))
git("commit", "-qam", "owner: a new no-pick answer")
git("update-ref", "refs/remotes/origin/" + branch, "HEAD")
git("reset", "-q", "--hard", base)
out = io.StringIO()
with patch.object(k, "fetch", return_value=None), patch.object(k, "wake_answer_park"), \
        patch.object(k, "judge_conditions", return_value=None), \
        patch.object(k, "nopick_holds", side_effect=k.Stop("git cat-file could not read: timed out")), \
        contextlib.redirect_stdout(out):
    k.pull(p)
text = p.read_text()
assert "void order not read" in out.getvalue(), out.getvalue()
assert text.rfind("**Reopened.**") > text.rfind("**Void.**"), text
print("Void review cases passed")
PY
check "$?" 0 "keel pull: a Void beside the owner's later answer, a gap, a reworded Void, rebase road and a failed read"

echo "keel pull: the pick of each changed answer, and intake's reopen"
# origin's URL reads as github.com (what locate() parses); insteadOf sends the traffic to a bare repo (keel.sh's way)
O="$T/origin.git"; git init -q --bare "$O"; URL=https://github.com/owner/repo.git
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0="url.$O.insteadOf" GIT_CONFIG_VALUE_0="$URL"
git -C "$R" checkout -q -b claude/t/2026-11-03-roads "$BASE"
git -C "$R" remote add origin "$URL"; git -C "$R" push -q origin claude/t/2026-11-03-roads 2>/dev/null
W="$T/web"; git clone -q -b claude/t/2026-11-03-roads "$URL" "$W"
python3 - "$W/docs/d.md" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("  ➤ Answer:\n", "  ➤ Answer:\n  neither, a third road\n", 1))
PY
GIT_COMMITTER_NAME=GitHub git -C "$W" commit -qam "Update d.md"; git -C "$W" push -q origin claude/t/2026-11-03-roads 2>/dev/null
k pull docs/d.md > "$T/pull.out" 2>&1; check "$?" "0" "pull takes the web edit in"
has "$T/pull.out" "D1 → neither, a third road (pick: none)" "…naming its pick"
has "$T/pull.out" "reopened: D1 — no listed option picked" "…and the reopen it wrote"
has "$R/docs/d.md" "> **Reopened.** no listed option picked" "the reopen is in the doc, for the checkpoint to commit"
check "$(held S1)" "3" "held from the web edit alone, before the reopen is committed"
k status docs/d.md --json --no-fetch > "$T/status.json" 2>/dev/null
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d.get("picks"), d.get("held"))' "$T/status.json")" "{'D1': 'none'} ['D1']" "status --json: the picks and the held items"
git -C "$R" commit -qam "checkpoint" -m "$AGENT"; git -C "$R" push -q origin claude/t/2026-11-03-roads 2>/dev/null
git -C "$W" pull -q --ff-only origin claude/t/2026-11-03-roads 2>/dev/null
python3 - "$W/docs/d.md" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("  neither, a third road\n", "  the keel is broken. The choice is B.\n", 1))
PY
GIT_COMMITTER_NAME=GitHub git -C "$W" commit -qam "Update d.md"; git -C "$W" push -q origin claude/t/2026-11-03-roads 2>/dev/null
k pull docs/d.md > "$T/pull.out" 2>&1
has "$T/pull.out" "D1 → the keel is broken. The choice is B. (pick: letter B)" "the owner's new Answer through pull, a pick stated as a later sentence (keel-sentence-pick): a letter"
lacks "$T/pull.out" "reopened:" "…which reopens nothing"
check "$(held S1)" "0" "…and releases the step"
git -C "$R" commit -qam "checkpoint" -m "$AGENT"; git -C "$R" push -q origin claude/t/2026-11-03-roads 2>/dev/null
git -C "$W" pull -q --ff-only origin claude/t/2026-11-03-roads 2>/dev/null
python3 - "$W/docs/d.md" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("  the keel is broken. The choice is B.\n", "  B\n", 1))
PY
GIT_COMMITTER_NAME=GitHub git -C "$W" commit -qam "Update d.md"; git -C "$W" push -q origin claude/t/2026-11-03-roads 2>/dev/null
k pull docs/d.md > "$T/pull.out" 2>&1
has "$T/pull.out" "D1 → B (pick: letter B)" "the owner's plain letter through pull, beside the stated pick: a letter"
check "$(held S1)" "0" "…and the step stays released"
git -C "$R" commit -qam "checkpoint" -m "$AGENT"; git -C "$R" push -q origin claude/t/2026-11-03-roads 2>/dev/null
git -C "$W" pull -q --ff-only origin claude/t/2026-11-03-roads 2>/dev/null
python3 - "$W/docs/d.md" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("  B\n", "  no, still a third road\n", 1))
PY
GIT_COMMITTER_NAME=GitHub git -C "$W" commit -qam "Update d.md"; git -C "$W" push -q origin claude/t/2026-11-03-roads 2>/dev/null
k pull docs/d.md > "$T/pull.out" 2>&1; git -C "$R" commit -qam "checkpoint" -m "$AGENT"; git -C "$R" push -q origin claude/t/2026-11-03-roads 2>/dev/null
check "$(held S1)" "3" "the owner's second no-pick through pull: held again"
git -C "$W" pull -q --ff-only origin claude/t/2026-11-03-roads 2>/dev/null
python3 - "$W/docs/d.md" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("  no, still a third road\n", "  A\n", 1))
PY
git -C "$W" commit -qam "builder on another host: the box" -m "$AGENT"; git -C "$W" push -q origin claude/t/2026-11-03-roads 2>/dev/null
k pull docs/d.md > "$T/pull.out" 2>&1
lacks "$T/pull.out" "picked:" "a builder's box edit pulled from GitHub: no Picked. taken in as the owner's (round 2, item 13)"
git -C "$R" commit -qam "checkpoint" -m "$AGENT"
check "$(held S1)" "3" "…and the step stays held"
has "$T/classes.out" "whole option text: ('letter', 'A') ('letter', 'B')" "an answer that is one option's whole text picks it (#504's review round)"
has "$T/classes.out" "a question of an option's words: ('none', None) ('none', None) ('none', None)" "a question made of an option's words is no pick (round 2)"
has "$T/classes.out" "but without a comma: ('none', None) ('none', None) ('none', None)" "a recommendation's but-clause read without a comma (round 2)"
has "$T/classes.out" "a conjunction kept before a refusal: ('none', None) ('none', None) ('none', None) ('none', None) ('recommended', None)" "a recommendation's and/then/but clause that refuses: none (round 3)"
has "$T/classes.out" "go words around an option's text: ('letter', 'A') ('letter', 'A') ('recommended', None)" "go words around one option's own text pick it, never the recommendation (round 3)"
has "$T/classes.out" "a negated keel step by its path: [] [] [('docs/x.md', 'S1')]" "a negated keel step named by its path names no step (round 3)"
has "$T/classes.out" "dash run fast: True" "a long dash run after a letter reads in time (#504's review round: the combo regex backtracked)"
has "$T/classes.out" "lead-in run fast: True ('letter', 'B')" "a long run of comma lead-ins before a stated pick reads in time (the build loop's round 1: the yes/no test backtracked exponentially)"

echo "#504's review round: the hold across a move, a stale archive ref, changed options; lint's words"
git -C "$R" checkout -q -b moved "$NOPICKED"
check "$(held S1)" "3" "the owner's no-pick holds before the move"
mkdir -p "$R/docs/record"; git -C "$R" mv docs/d.md docs/record/d.md; git -C "$R" commit -qm "builder: move the doc" -m "$AGENT"
k held docs/record/d.md S1 > "$T/held.out" 2>&1; check "$?" "3" "a builder's git mv of the doc keeps the hold on its new path"
git -C "$R" checkout -q -b arch-old "$BASE"
git -C "$R" show "$NOPICKED:docs/d.md" > "$R/docs/arch.md"; git -C "$R" add docs/arch.md; git -C "$R" commit -qm "a design, the owner's no-pick"
git -C "$R" update-ref refs/archive/arch-old HEAD
git -C "$R" checkout -q -b arch-new "$BASE"
git -C "$R" show design-ok:docs/okside.md > "$R/docs/arch.md"; git -C "$R" add docs/arch.md; git -C "$R" commit -qm "the design rewritten, the owner's B"
git -C "$R" checkout -q --detach "$BASE"
printf 'Task: build it\nSteps: S1 of docs/arch.md\n' > "$T/b20.md"
k held --brief "$T/b20.md" > "$T/held.out" 2>&1; check "$?" "3" "the old line still a branch: its tip holds"
git -C "$R" branch -q -D arch-old
k held --brief "$T/b20.md" > "$T/held.out" 2>&1; check "$?" "0" "…the old line only under refs/archive: no tip of it, the live line's B stands"
git -C "$R" checkout -q -b optmoved "$NOPICKED"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("  - B — another road\n", "  - B — another road\n  - C — I don't like any of these options, the finish should be like any other task\n", 1))
PY2
git -C "$R" commit -qam "builder: a third option" -m "$AGENT"
check "$(held S1)" "3" "a builder's new option the owner's words now read as: still held"
lacks "$T/held.out" "confirmed" "…and no confirm asked of a letter the owner never wrote"
has "$T/held.out" "only because the options changed since the answer" "…saying the options changed"
# round 2: a move whose old path stopped reading for a while is cleared by the next version that reads, as unmoved
git -C "$R" checkout -q -b moved-slip "$NOPICKED"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("## Action plan", "- **D1 — a second one**\n  - A — x\n  - B — y\n\n  ➤ Answer:\n\n## Action plan", 1))
PY2
git -C "$R" commit -qam "builder: a D-id twice" -m "$AGENT"
mkdir -p "$R/docs/record"; git -C "$R" mv docs/d.md docs/record/d.md; git -C "$R" commit -qm "builder: move the doc" -m "$AGENT"
sed -i.bak 's/^- \*\*D1 — a second one\*\*/- **D2 — a second one**/' "$R/docs/record/d.md" && rm -f "$R/docs/record/d.md.bak"
git -C "$R" commit -qam "builder: the D-id fixed" -m "$AGENT"
k held docs/record/d.md S1 > "$T/held.out" 2>&1; check "$?" "3" "a move over a version that did not read: the owner's no-pick still holds, never could-not-tell for good"
python3 - "$R/docs/record/d.md" <<'PY2'
import re, sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  B\n", s, count=1))
PY2
git -C "$R" commit -qam "the owner's B"
k held docs/record/d.md S1 > "$T/held.out" 2>&1; check "$?" "0" "…and the owner's B on the moved doc releases it"
# round 2: a box a session set to B in the commit that wrote the reopen: the "confirmed" advice, never "options changed"
git -C "$R" checkout -q -b boxreopen "$BASE"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("  ➤ Answer:\n", "  ➤ Answer:\n  B\n\n  > **Reopened.** no listed option picked — x\n", 1))
PY2
git -C "$R" commit -qam "session: B and the reopen" -m "$AGENT"
check "$(held S1)" "3" "a session commit of a builder's B with the reopen: held"
lacks "$T/held.out" "only because the options changed" "…never said to be the options' doing"
has "$T/held.out" '"B, confirmed"' "…the owner asked to write it again"
# round 2: status --json holds what keel held holds where a builder deleted the options
git -C "$R" checkout -q -b claude/noopts "$NOPICKED"
# Model the doc's published answer lines locally, so an empty box reaches the hold verdict.
git -C "$R" update-ref refs/remotes/origin/claude/noopts HEAD
sed -i.bak -e '/^  - A — one road$/d' -e '/^  - B — another road$/d' "$R/docs/d.md" && rm -f "$R/docs/d.md.bak"
git -C "$R" commit -qam "builder: the options dropped" -m "$AGENT"
check "$(held S1) $(k status docs/d.md --json --no-fetch | python3 -c 'import json,sys; print(json.load(sys.stdin).get("held"))')" "3 ['D1']" "options a builder deleted: keel held and status --json agree"
answer ""; git -C "$R" commit -qam "builder: the box emptied" -m "$AGENT"
check "$(held S1) $(k status docs/d.md --json --no-fetch | python3 -c 'import json,sys; print(json.load(sys.stdin).get("held"))')" "3 ['D1']" "…and with the box emptied too (round 3)"
# round 3: a moved doc's hint reads the box at the hold's start on the old path
git -C "$R" checkout -q -b optmoved2 "$NOPICKED"
mkdir -p "$R/docs/x"; git -C "$R" mv docs/d.md docs/x/d.md; git -C "$R" commit -qm "builder: move the doc" -m "$AGENT"
python3 - "$R/docs/x/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("  - B — another road\n", "  - B — another road\n  - C — I don't like any of these options, the finish should be like any other task\n", 1))
PY2
git -C "$R" commit -qam "builder: a third option" -m "$AGENT"
k held docs/x/d.md S1 > "$T/held.out" 2>&1; check "$?" "3" "a moved doc whose options changed under the owner's words: held"
has "$T/held.out" "only because the options changed since the answer" "…saying the options changed, as unmoved"
# the landing review's round 1: a builder's `Pick: any` under the owner's two letters names the mark, not the options
git -C "$R" checkout -q -b marked-since "$BASE"
answer "A, B"; git -C "$R" commit -qam "the owner's A, B"
check "$(held S1)" "3" "the owner's A, B on an unmarked item holds"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("  Reversible: yes\n", "  Pick: any\n\n  Reversible: yes\n", 1))
PY2
git -C "$R" commit -qam "builder: mark the item" -m "$AGENT"
check "$(held S1)" "3" "a builder's mark releases nothing"
has "$T/held.out" "read as A + B only because the item was marked \`Pick: any\` since the answer" "…naming the mark as what changed"
lacks "$T/held.out" "only because the options changed" "…never the options"
# the finish review: a builder's `Pick: one` beside a new option is no `Pick: any` mark; the options changed
git -C "$R" checkout -q -b one-since "$NOPICKED"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
s = s.replace("  - B — another road\n", "  - B — another road\n  - C — I don't like any of these options, the finish should be like any other task\n", 1)
open(p, "w").write(s.replace("  Reversible: yes\n", "  Pick: one\n\n  Reversible: yes\n", 1))
PY2
git -C "$R" commit -qam "builder: a third option, marked pick-one" -m "$AGENT"
check "$(held S1)" "3" "a builder's third option with a Pick: one mark: held"
has "$T/held.out" "only because the options changed since the answer" "…saying the options changed"
lacks "$T/held.out" "marked \`Pick: any\`" "…never a Pick: any mark"
# the finish review's round 2: a builder's removal of the mark under an owner's words names the removal
git -C "$R" checkout -q -b unmarked-since "$BASE"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("  Reversible: yes\n", "  Pick: any\n\n  Reversible: yes\n", 1))
PY2
git -C "$R" commit -qam "the item marked" -m "$AGENT"
answer "go with B"; git -C "$R" commit -qam "the owner's go with B"
check "$(held S1)" "3" "the owner's go with B on a marked item holds"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("  Pick: any\n\n", "", 1))
PY2
git -C "$R" commit -qam "builder: unmark the item" -m "$AGENT"
check "$(held S1)" "3" "a builder's removal of the mark releases nothing"
has "$T/held.out" "read as B only because the item's \`Pick: any\` mark was removed since the answer" "…naming the removal"
lacks "$T/held.out" "the item was marked \`Pick: any\`" "…never an added mark"
# round 3: an owner's two-paragraph pick in a gap is the owner's, as a one-line one is
git -C "$R" checkout -q -b gap2p "$BASE"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("## Action plan", "- **D1 — a second one**\n  - A — x\n  - B — y\n\n  ➤ Answer:\n\n## Action plan", 1))
PY2
git -C "$R" commit -qam "builder: a D-id twice" -m "$AGENT"
answer $'B\n\n  Thanks, for now.'; git -C "$R" commit -qam "the owner's answer"
sed -i.bak 's/^- \*\*D1 — a second one\*\*/- **D2 — a second one**/' "$R/docs/d.md" && rm -f "$R/docs/d.md.bak"
git -C "$R" commit -qam "builder: the D-id fixed" -m "$AGENT"
check "$(held S1)" "0" "the owner's two-paragraph B in a gap: the owner's pick, not held"
# round 3: a ref named by its name: the note shows its commit
git -C "$R" checkout -q -b fixture/h/2026-11-05-topic "$BASE"
printf 'Task: build it\nSteps: S1 of docs/nowhere.md\n' > "$T/b21.md"
k held --brief "$T/b21.md" --ref refs/heads/fixture/h/2026-11-05-topic > "$T/held.out" 2>&1; check "$?" "4" "a doc absent at a named ref: could not judge"
has "$T/held.out" "is not on $(git -C "$R" rev-parse --short=12 HEAD)" "…naming the ref's commit, never refs/heads/c"
# round 3: the other worktree's newer release beats the ref's stale hold
git -C "$R" worktree add -q "$T/wt-later" -b design-later "$NOPICKED"
python3 - "$T/wt-later/docs/d.md" <<'PY2'
import re, sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  B\n", s, count=1))
PY2
git -C "$T/wt-later" commit -qam "the owner's B"
printf 'Task: build it\nSteps: S1 of %s/docs/d.md\n' "$T/wt-later" > "$T/b22.md"
k held --brief "$T/b22.md" --ref "$NOPICKED" > "$T/held.out" 2>&1; check "$?" "0" "a ref's no-pick, released by the owner's B in the worktree the brief names: not held"
# the finish review: a worktree that took the ref's no-pick in by a merge never walked it, so the ref's hold stands
git -C "$R" worktree add -q "$T/wt-merge" -b design-merge "$BASE"
echo x > "$T/wt-merge/other.txt"; git -C "$T/wt-merge" add other.txt; git -C "$T/wt-merge" commit -qm "builder: other work" -m "$AGENT"
git -C "$T/wt-merge" merge -q --no-ff --no-edit "$NOPICKED" -m "Merge the design" -m "$AGENT"
printf 'Task: build it\nSteps: S1 of %s/docs/d.md\n' "$T/wt-merge" > "$T/b23.md"
k held --brief "$T/b23.md" --ref "$NOPICKED" > "$T/held.out" 2>&1; check "$?" "3" "a ref's no-pick the brief's worktree merged in: held"
python3 - "$T/wt-merge/docs/d.md" <<'PY2'
import re, sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  B\n", s, count=1))
PY2
git -C "$T/wt-merge" commit -qam "the owner's B"
k held --brief "$T/b23.md" --ref "$NOPICKED" > "$T/held.out" 2>&1; check "$?" "0" "…then the owner's B in that worktree: released, as the worktree reads it (the finish review's round 2)"
git -C "$R" checkout -q --detach "$NOPICKED"
k lint --strict docs/d.md > "$T/lint.out" 2>&1
has "$T/lint.out" "only git's history can hold the step after it" "lint --strict on a no-pick that never met intake: never says nothing holds it"

# rabbit-holes S5: handing keel held a Save (--save and a Seed: commit's .save)
printf 'Task: build S1\nSteps: S1 of docs/d.md\n' > "$T/bs5.md"
cat > "$T/sv-pick.json" <<'JSON'
{"rel": "docs/d.md", "saves": [{"seq": 1, "at": "2026-11-05T12:00:00Z", "from": "acct-owner", "data": {"items": {"D1": "B"}}}]}
JSON
cat > "$T/sv-none.json" <<'JSON'
{"rel": "docs/d.md", "saves": [{"seq": 1, "at": "2026-11-05T12:00:00Z", "from": "acct-owner", "data": {"items": {"D1": "neither road"}}}]}
JSON
cat > "$T/sv-collab.json" <<'JSON'
{"rel": "docs/d.md", "saves": [{"seq": 1, "at": "2026-11-05T12:00:00Z", "from": "collab-viewer", "data": {"items": {"D1": "B"}}}]}
JSON
k held --brief "$T/bs5.md" --ref "$NOPICKED" > "$T/held.out" 2>&1; check "$?" "3" "S5: without a Save, the ref's no-pick holds"
k held --brief "$T/bs5.md" --ref "$NOPICKED" --save "$T/sv-pick.json" > "$T/held.out" 2>&1; check "$?" "0" "S5: handed a Save that picks B, keel held releases"
k held --brief "$T/bs5.md" --ref "$NOPICKED" --save "$T/sv-none.json" > "$T/held.out" 2>&1; check "$?" "3" "S5: handed a Save that picks none, keel held still holds"
python3 - "$T" <<'PY2'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
payload = json.loads((root / "sv-pick.json").read_text())
for n, seq in enumerate(["2", 2.0, True, [], {}, None, -1]):
    bad = dict(payload["saves"][0], seq=seq)
    (root / ("sv-bad-%d.json" % n)).write_text(json.dumps(dict(payload, saves=payload["saves"] + [bad])))
PY2
for bad in "$T"/sv-bad-*.json; do
  k held --brief "$T/bs5.md" --ref "$NOPICKED" --save "$bad" > "$T/held.out" 2>&1
  check "$?" "4" "S5: a malformed Save sequence is unjudged, never a crashed or passing hold ($bad)"
  has "$T/held.out" 'invalid `seq`' "  …the invalid sequence is named"
done
mkdir -p "$T/ovcfg/keel"; printf 'acct-owner\n' > "$T/ovcfg/keel/owner-viewers"
REGATTA_CONFIG="$T/ovcfg" "$B/keel" held --repo "$R" --brief "$T/bs5.md" --ref "$NOPICKED" --save "$T/sv-collab.json" > "$T/held.out" 2>&1
check "$?" "3" "S5: a collaborator's Save under keel/owner-viewers does not release the hold"
REGATTA_CONFIG="$T/ovcfg" "$B/keel" held --repo "$R" --brief "$T/bs5.md" --ref "$NOPICKED" --save "$T/sv-pick.json" > "$T/held.out" 2>&1
check "$?" "0" "S5: the owner's Save under keel/owner-viewers releases the hold"
CLAUDE_UNATTENDED=1 "$B/keel" held --repo "$R" --brief "$T/bs5.md" --ref "$NOPICKED" --save "$T/sv-pick.json" > "$T/held.out" 2>&1
check "$?" "4" "S5: CLAUDE_UNATTENDED refuses --save (exit 4)"
REGATTA_UNATTENDED=1 "$B/keel" held --repo "$R" --brief "$T/bs5.md" --ref "$NOPICKED" --save "$T/sv-pick.json" > "$T/held.out" 2>&1
check "$?" "4" "S5: REGATTA_UNATTENDED refuses --save (exit 4)"

git -C "$R" checkout -q -b s5-seed "$NOPICKED"
mkdir -p "$R/docs/handoff"
cp "$T/bs5.md" "$R/docs/handoff/2026-11-05-s5seed.md"
cp "$T/sv-pick.json" "$R/docs/handoff/2026-11-05-s5seed.save"
git -C "$R" add docs/handoff/2026-11-05-s5seed.md docs/handoff/2026-11-05-s5seed.save
git -C "$R" commit -qm "Seed: s5seed" -m "Prompt:
> build S1" -m "Seeded-By: demo/shell on laptop
$AGENT"
k held --brief "$R/docs/handoff/2026-11-05-s5seed.md" --ref HEAD > "$T/held.out" 2>&1
check "$?" "0" "S5: an unstarted Seed: commit's .save releases keel held on the fire path"
git -C "$R" checkout -q -b s5-mainline "$BASE"
echo m > "$R/main.txt"; git -C "$R" add main.txt; git -C "$R" commit -qm "main moved on" -m "$AGENT"
git -C "$R" checkout -q s5-seed
git -C "$R" merge -q --no-ff --no-edit s5-mainline
k held --brief "$R/docs/handoff/2026-11-05-s5seed.md" --ref HEAD > "$T/held.out" 2>&1
check "$?" "0" "S5: dispatch's merge of main before fire keeps the Seed: commit's .save valid"
echo w > "$R/work.txt"; git -C "$R" add work.txt; git -C "$R" commit -qm "builder: started without pulling" -m "$AGENT"
k held --brief "$R/docs/handoff/2026-11-05-s5seed.md" --ref HEAD > "$T/held.out" 2>&1
check "$?" "3" "S5: once a session commits on the branch, .save no longer shields an unpulled git hold"

git -C "$R" checkout -q -b s5-forged "$NOPICKED"
mkdir -p "$R/docs/handoff"
cp "$T/bs5.md" "$R/docs/handoff/2026-11-05-forged.md"
cp "$T/sv-pick.json" "$R/docs/handoff/2026-11-05-forged.save"
git -C "$R" add docs/handoff/2026-11-05-forged.md docs/handoff/2026-11-05-forged.save
git -C "$R" commit -qm "builder: forged .save" -m "$AGENT"
k held --brief "$R/docs/handoff/2026-11-05-forged.md" --ref HEAD > "$T/held.out" 2>&1
check "$?" "3" "S5: a .save committed outside pickup seed releases nothing"

git -C "$R" checkout -q -b s5-bad-sequence "$NOPICKED"
mkdir -p "$R/docs/handoff"
cp "$T/bs5.md" "$R/docs/handoff/2026-11-05-badseq.md"
cp "$T/sv-bad-0.json" "$R/docs/handoff/2026-11-05-badseq.save"
git -C "$R" add docs/handoff/2026-11-05-badseq.md docs/handoff/2026-11-05-badseq.save
git -C "$R" commit -qm "Seed: badseq" -m "Seeded-By: demo/shell on laptop
$AGENT"
k held --brief "$R/docs/handoff/2026-11-05-badseq.md" --ref HEAD > "$T/held.out" 2>&1
check "$?" "4" "S5: a seed's mixed integer/string Save sequences are unjudged on the fire path too"
has "$T/held.out" 'invalid `seq`' "  …the seed's malformed sequence is named"

git -C "$R" checkout -q -b s5-reopened "$NOPICKED"
python3 - "$R/docs/d.md" <<'PY2'
import sys
p = sys.argv[1]
t = open(p).read()
open(p, "w").write(t.replace("  neither road\n", "  neither road\n\n  > **Reopened.** no listed option picked — the owner's new Answer releases the step after this (D1).\n", 1))
PY2
git -C "$R" commit -qam "intake: reopened D1" -m "$AGENT"
REOPEN_TIP=$(git -C "$R" rev-parse HEAD)
k held --brief "$T/bs5.md" --ref "$REOPEN_TIP" > "$T/held.out" 2>&1; check "$?" "3" "S5: an intake-reopened ref holds without a Save"
k held --brief "$T/bs5.md" --ref "$REOPEN_TIP" --save "$T/sv-none.json" > "$T/held.out" 2>&1; check "$?" "3" "S5: an intake-reopened ref handed a none Save still holds"
k held --brief "$T/bs5.md" --ref "$REOPEN_TIP" --save "$T/sv-pick.json" > "$T/held.out" 2>&1; check "$?" "0" "S5: an intake-reopened ref handed a picked Save releases"

echo "relay-letter (2026-11-24): a skipper's --pick is read as its letter, in a new-shape item"
cat > "$T/relay.py" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
sys.argv = ["keel"]
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
cv = [("A", "rent a cloud VM"), ("B", "a cron job on the node"), ("C", "do nothing for now")]
sk = "Relayed from sk (skipper, 2026-11-24): "
for want, answer in [
        ("letter B", sk + "B — session 7c5cda81-8607-4585"),
        ("letter B", sk + "B — session 7c5cda81"),
        # words after the session are someone else's (the owner's same-line correction on a page Save; the landing
        # review): the skipper's reason goes to the ask log, never the box, so the closed shapes judge them
        ("none", sk + "B — session 7c5cda81: the cron job is enough — no, C instead: keep it off the node"),
        ("none", sk + "D — session 7c5cda81: a letter the item does not list"),
        ("none", sk + "B — taken by the skipper (reversible, the recommended pick): words"),   # 2026-11-23's shape
        ("none", sk + "B — session: words"), ("none", sk + "B—session x: words"),
        ("none", "B — session 7c5cda81: words"),   # no relay head: the owner's words, by S6's shapes
        ("none", "Relayed from x (Sam's form, 2026-11-24): B — session 7c5cda81: but do not build it"),   # the owner's
        ("letter B", "Relayed from x (Sam's form, 2026-11-24): B"),
        ("none", sk + "B — session 7c5cda81 but the owner said no"),   # words with no colon: not the shape
        # a second line in the box is someone else's (the build review's round 1): the closed shapes judge it
        ("none", sk + "B — session 7c5cda81: the cron job is enough\nNo — A, I want the VM; do not build B")]:
    pk, l = k.pick_of(answer, cv)
    got = pk + (" " + l if l else "")
    print("%s %s | %s" % ("ok  " if got == want else "FAIL", want, answer[:70]))
doc = """# T

## Decisions

- **D1 — where the job runs**
  - A — rent a cloud VM
  - B — a cron job on the node

  Reversible: %s

  ➤ Recommended: B

  ➤ Answer:
  %s
%s"""
cases = [
    ("yes", sk + "B — session 7c5cda81", "", "settled True reopened [] pick letter"),
    # a relay in a Reversible: no box reads as main read it: helm's ask keeps new ones out, and judging old ones here
    # reopened decisions already carried out (the build review's round 2)
    ("no", sk + "B", "", "settled True reopened [] pick letter"),
    ("no", "Relayed from x (Sam's form, 2026-11-24): B", "", "settled True reopened [] pick letter"),
    # a builder's own reply under a skipper's free text: the reopen stands, and nothing settles it
    ("yes", sk + "B — taken by the skipper: the cron job is enough",
     "\n  > **Revised.** went with B\n", "settled False reopened ['D1'] pick none"),
]
for rev, ans, tail, want in cases:
    t, reo, _ = k.mark_nopicks(doc % (rev, ans, tail))
    lines, items, _ = k.parse(t)
    it = items[0]
    got = "settled %s reopened %s pick %s" % (k.yolo_settled(it, lines), reo, k.item_pick(it))
    print("%s %s | %s %s" % ("ok  " if got == want else "FAIL: " + got + " /", want, rev, ans[:50]))
# an old-shape item (no ➤ Recommended:) joins its box's lines: the shape is never read there (round 2)
old = """# T

## Decisions

- **D1 — where the job runs**
  - A — rent a cloud VM
  - B — a cron job on the node

  ➤ Answer: %s
  No — A, I want the VM; do not build B
""" % (sk + "B — session x1: the cron job is enough")
it = k.parse(old)[1][0]
got = "%s %s" % (it["shape"], k.item_pick(it))
print("%s old-shape box with the owner's line under it: %s" % ("ok  " if got == "old none" else "FAIL: " + got + " /", "old none"))
PY
KEEL="$B/keel" T="$T" python3 "$T/relay.py" > "$T/relay.out" 2>&1
sed 's/^/  /' "$T/relay.out"
check "$(grep -c '^ok  ' "$T/relay.out")" "17" "relay-letter: every case as written"
lacks "$T/relay.out" "FAIL" "  …and none failed"

echo "a land and split's step owes a fresh architect's design pass (rabbit-holes S8, D11-B)"
# the doc build-review's `split` leaves: S1 done, S2 the rest, its `## Split from S1 into S2` section with the findings
RS="$T/split"; git init -q "$RS"; mkdir -p "$RS/docs"
cat > "$RS/docs/s.md" <<'EOF'
# Split — a build that tripped twice (design, 2026-11-26)

Status: building — 0 of 0 decisions answered · action plan: 1 of 3 steps done

## Action plan — the steps

- **S1 — build it** — the work · session `worker` · status: done 2026-11-26 claude/x
- **S2 — the rest of S1, split at its review loop's trip** — S1's open findings ("Split from S1 into S2" below), which owe a fresh architect's design pass before this step's build · session `worker` · after: S1 · status: not started
- **S3 — measure** — later · session `worker` · after: S1 · status: not started

## Split from S1 into S2 (2026-11-26, the trip at abcdef123)

Written by `build-review split`.

```text
    | a.py:1 — [S2] a defect
    | verdict: WRONG
```

```text
## Split from S1 into S3 (a heading inside a fence is no split)
```

## Open feedback
EOF
git -C "$RS" add -A; git -C "$RS" commit -qm "Docs: split S1's open findings into S2 (D11-B)" -m "$AGENT"
SPLIT=$(git -C "$RS" rev-parse HEAD)
ks() { (cd "$RS" && python3 "$B/keel" "$@"); }
sheld() { ks held docs/s.md "$@" > "$T/sheld.out" 2>&1; echo $?; }
check "$(sheld S2)" "3" "the split's step is held until its design pass"
has "$T/sheld.out" "held: docs/s.md S2 waits on a fresh architect's design pass of its \`Split from … into S2\` section" "  saying what it waits on"
lacks "$T/sheld.out" "Design-pass:" "  never the recipe a builder could follow"
check "$(sheld S1)" "0" "the step it split from, done: not held"
check "$(sheld S3)" "0" "a step no split section names (a heading inside a fence): not held"
printf 'Task: build the rest\nSteps: S2 of docs/s.md\n' > "$T/bs.md"
(cd "$RS" && python3 "$B/keel" held --brief - < "$T/bs.md") > "$T/sheld.out" 2>&1; check "$?" "3" "a brief naming the split's step: held, as dispatch and pickup read it"
cat > "$T/card.py" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader
sys.argv = ["keel"]
k = SourceFileLoader("keel", os.environ["KEEL"]).load_module()
lines = open(os.environ["DOC"]).read().split("\n")
plan = k.plan_context(lines, k.parse("\n".join(lines))[1])
s2 = plan["steps"]["S2"]
card = k.step_card_html(dict(k.step_card(lines[s2["line"]]), id="S2", date="", branch="", note="", human_why=""), plan, "", "")
print(k.step_state(s2, plan), k.step_state(plan["steps"]["S3"], plan), ">design pass</span>" in card, "waits on a design pass" in card)
PY
check "$(KEEL="$B/keel" DOC="$RS/docs/s.md" python3 "$T/card.py")" "waiting ready True True" "the Course card: S2 waits on its design pass, S3 ready"
git -C "$RS" checkout -q -b line "$SPLIT"
python3 - "$RS/docs/s.md" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("Written by `build-review split`.\n", "Written by `build-review split`.\n\n> **Design pass.** the remainder redesigned: two steps below\n", 1))
PY
git -C "$RS" commit -qam "Docs: the design pass" -m "$AGENT"
check "$(sheld S2)" "0" "a \`> **Design pass.**\` line in its section: released, the line alone (curation keeps it)"
check "$(KEEL="$B/keel" DOC="$RS/docs/s.md" python3 "$T/card.py")" "ready ready False False" "  and the card reads it ready"
git -C "$RS" checkout -q -b redesign "$SPLIT"
python3 - "$RS/docs/s.md" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("## Open feedback", "### Redesign? — the landing's loop (D12)\n\n- **D12 — redesign?**\n\n  > **Design pass.** D12's options revised\n\n## Open feedback", 1))
PY
git -C "$RS" commit -qam "Docs: a later Redesign? item, passed" -m "$AGENT"
check "$(sheld S2)" "3" "a design pass under a later \`### Redesign?\` after the split section: S2 still held (S8's landing review, round 2's review)"
git -C "$RS" checkout -q -b trailer "$SPLIT"
printf '\n' >> "$RS/docs/s.md"; git -C "$RS" commit -qam "Docs: the design pass" -m "Design-pass: docs/s.md S2" -m "$AGENT"
check "$(sheld S2)" "0" "a commit carrying Design-pass: docs/s.md S2: released"
sed -i.bak 's/· after: S1 · status: not started/· after: S1 · status: done 2026-11-28/' "$RS/docs/s.md" && rm -f "$RS/docs/s.md.bak"
check "$(KEEL="$B/keel" DOC="$RS/docs/s.md" python3 "$T/card.py" | cut -d' ' -f1,3,4)" "done False False" "  built after the trailer's release: its card shows no open design pass (the landing review)"
git -C "$RS" checkout -q -- docs/s.md
git -C "$RS" checkout -q -b other "$SPLIT"
printf '\n' >> "$RS/docs/s.md"; git -C "$RS" commit -qam "Docs: another" -m "Design-pass: docs/record/s.md S2" -m "$AGENT"
check "$(sheld S2)" "3" "  one naming another doc releases nothing"
git -C "$RS" checkout -q -b item "$SPLIT"
printf '\n' >> "$RS/docs/s.md"; git -C "$RS" commit -qam "Docs: another" -m "Design-pass: docs/s.md D2" -m "$AGENT"
check "$(sheld S2)" "3" "  nor one naming a D-item of the same number"
git -C "$RS" checkout -q -b reply "$SPLIT"
python3 - "$RS/docs/s.md" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("Written by `build-review split`.\n", "Written by `build-review split`.\n\n> **Revised.** the builder's own reading\n", 1))
PY
git -C "$RS" commit -qam "Docs: a reply" -m "$AGENT"
check "$(sheld S2)" "3" "  nor a builder's reply in the section"

# the doc absent at the ref (a seed's base): each tip that touched it is judged, and a tip holding the split's start
# and its design pass releases it (S8's landing review: the item's spaces read it as a path and "pass", never released)
RA="$T/split-absent"; git init -q "$RA"; git -C "$RA" commit -q --allow-empty -m "base"
git -C "$RA" branch -q base
git -C "$RA" checkout -q -b x
mkdir -p "$RA/docs"; git -C "$RS" show "$SPLIT:docs/s.md" > "$RA/docs/s.md"
git -C "$RA" add -A; git -C "$RA" commit -qm "Docs: split S1's open findings into S2 (D11-B)" -m "$AGENT"
ka() { (cd "$RA" && python3 "$B/keel" held docs/s.md S2 --ref base) > "$T/sheld.out" 2>&1; echo $?; }
check "$(ka)" "3" "the doc absent at the ref, one tip with the split and no pass: held"
git -C "$RA" checkout -q -b y
python3 - "$RA/docs/s.md" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("Written by `build-review split`.\n", "Written by `build-review split`.\n\n> **Design pass.** the remainder redesigned\n", 1))
PY
git -C "$RA" commit -qam "Docs: the design pass" -m "$AGENT"
git -C "$RA" checkout -q base
check "$(ka)" "0" "  a later tip holding that start and its design pass: released"
# a seed's brief beside the architect's design worktree: the hold starts at the split's own commit, so the design pass
# there releases it as it releases a D-item's (S8's landing review, round 2: it started at the seed tip and never released)
RD="$T/split-seed"; git init -q "$RD"; mkdir -p "$RD/docs"; git -C "$RS" show "$SPLIT:docs/s.md" > "$RD/docs/s.md"
git -C "$RD" add -A; git -C "$RD" commit -qm "Docs: split S1's open findings into S2 (D11-B)" -m "$AGENT"
RDS=$(git -C "$RD" rev-parse HEAD)
git -C "$RD" worktree add -q -b design "$T/split-design" "$RDS"
python3 - "$T/split-design/docs/s.md" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("Written by `build-review split`.\n", "Written by `build-review split`.\n\n> **Design pass.** redesigned\n", 1))
PY
git -C "$T/split-design" commit -qam "Docs: the design pass" -m "$AGENT"
git -C "$RD" checkout -q -b seed "$RDS"; mkdir -p "$RD/docs/handoff"
printf 'Task: build S2\nSteps: S2 of %s/docs/s.md\n' "$T/split-design" > "$RD/docs/handoff/2026-11-28-s2.md"
git -C "$RD" add -A; git -C "$RD" commit -qm "Docs: seed" -m "$AGENT"
(cd "$RD" && python3 "$B/keel" held --brief docs/handoff/2026-11-28-s2.md) > "$T/sheld.out" 2>&1
check "$?" "0" "a seed's brief naming the design worktree's doc, its design pass made there: released"

echo "keel-answer-shapes S2: a Pick: any item reads a set, by a closed grammar; an unmarked item reads as before"
cat > "$T/anyset.py" <<'PY'
import contextlib, importlib.util, io, os, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
sys.argv = ["keel"]
loader = SourceFileLoader("keel", os.environ["KEEL"])   # exec_module: Python 3.15 removed load_module
k = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(k)
out = []
def ok(cond, what):
    out.append(("ok   " if cond else "FAIL ") + what)
DASH = "—"
doc = """# Shares

- **D1 — which shares run on a pull request**
  - A — the Linux share
  - B — the Mac share
  - C — the twin's gate
  - D — the nightly digest

%s

  Reversible: yes

  ➤ Recommended: %s

  ➤ Answer:
  %s

---
"""
MARK = "  Pick: any"
def item(answer="", rec="A + C", mark=MARK):
    lines, items, _ = k.parse(doc % (mark, rec, answer))
    return items[0], lines
# the mark: a line of its own, read from the agent's lines outside a fence; anything else leaves the item pick-one
for line, want in [("  Pick: any", "any"), ("  **Pick:** any", "any"), ("  - Pick: any", "any"), ("  *Pick*: Any", "any"),
                   ("  Pick: one", "one"), ("  Pick: some", None), ("  **Pick: C.** the cheap one", None),
                   ("  Pick: any of them", None), ("  Pick: any, I think", None), ("", None),
                   ("  ```\n  Pick: any\n  ```", None)]:
    it, _ = item(mark=line)
    ok(it.get("pick_mode") == want, "the mark %r reads %s" % (line, want))
it, _ = item(mark="", answer="Pick: any")
ok("pick_mode" not in it, "a Pick: line in the owner's box is no mark")
it, _ = item(mark="")
ok("pick_mode" not in it, "an unmarked item parses with no pick_mode key: its dict is what it was (R2)")
# the reference reader's grammar (the design's probes/set_reader.py, its 56 cases of the owner's words), over A to D
CASES = [
    ("A, C", "set", "AC"), ("A,C", "set", "AC"), ("A and C", "set", "AC"), ("A + C", "set", "AC"),
    ("A & C", "set", "AC"), ("A, B and D", "set", "ABD"), ("A, B, and D", "set", "ABD"), ("C, A", "set", "AC"),
    ("a, c", "set", "AC"), ("A, c", "set", "AC"), ("**A, C**", "set", "AC"), ("A, C please", "set", "AC"),
    ("A, C — as recommended", "set", "AC"), ("A, not C", "set", "A"), ("A only", "set", "A"), ("B", "set", "B"),
    ("A+C", "set", "AC"), ("[A, C]", "set", "AC"),
    ("none", "set", ""), ("none of them", "set", ""), ("none of these", "set", ""), ("None.", "set", ""),
    ("= recommended", "recommended", None), ("= recommended (accept all)", "recommended", None),
    ("as recommended", "recommended", None), ("yes", "recommended", None),
    ("AC", "none", None), ("A C", "none", None), ("A/C", "none", None), ("all but B", "none", None),
    ("all", "none", None), ("all of them", "none", None), ("all four", "none", None), ("All, thanks", "none", None),
    ("all three", "none", None), ("both", "none", None), ("neither", "none", None), ("[]", "none", None),
    ("A + C — do not ship", "none", None), ("A + C, but not yet", "none", None),
    ("B > A > C", "none", None), ("A, E", "none", None), ("A, A", "none", None),
    ("A, C, but skip D", "none", None), ("A, C?", "none", None), ("A, C — but cap it at 7 days", "none", None),
    ("none of these work, redesign it", "none", None), ("None of A, B, C", "none", None),
    ("A simple cron job", "none", None), ("I think A and C", "none", None), ("a cron job, and C", "none", None),
    ("A: yes, B: no, C: yes, D: no", "none", None), ("A if the probe passes, else B", "none", None),
    ("not now", "none", None), ("7", "none", None), ("everything", "none", None),
    # this build's own: a word that stands for letters beside a go-ahead, an option's words alone, a choice verb
    ("yes, all of them", "none", None), ("yes all", "none", None), ("the Mac share", "none", None),
    ("go with B", "none", None), ("B — the Mac share", "set", "B"), ("Other — A + C", "set", "AC"),
    # round 1 of the build review: a list after an exclusion, a lowercase letter beside go-ahead or delegation words
    ("A, not C, D", "none", None), ("A, not B, C", "none", None), ("A + D, not B, C", "none", None),
    ("A, not B and C", "none", None), ("A + C, not B", "set", "AC"), ("yes a", "none", None), ("ok a", "none", None),
    ("go ahead a", "none", None), ("your call, a", "none", None), ("a, your call", "none", None),
    ("you decide a", "none", None), ("your call", "recommended", None),
    # the landing review's round 1: a delay word after several letters may put off the last one alone; a set of one
    # keeps the pick-one tail; a joiner after I or A is letters, never the pronoun or the article
    ("A + C, B later", "none", None), ("A, C and D later", "none", None), ("A + C, D whenever", "none", None),
    ("A + C and D, not urgent", "none", None), ("A + C, D low priority", "none", None),
    ("A and C, D when you can", "none", None), ("A, C, D to start with", "none", None), ("A, C, B — later", "none", None),
    ("B later", "set", "B"), ("A and B", "set", "AB"),
    # the finish review: a comparing, choosing or judging phrase after several letters may be the last one's alone;
    # an approval stays a set
    ("A, C is better", "none", None), ("A, C is my pick", "none", None), ("A, C it is", "none", None),
    ("B, D is my choice", "none", None), ("A and C is better", "none", None), ("A + C is the one", "none", None),
    ("A, C is fine", "set", "AC"), ("B is better", "set", "B"),
    ("A, C seems best", "none", None), ("A, C is right", "none", None), ("A, C seems right", "none", None),
    ("A, C looks right", "none", None), ("A, C is enough", "none", None), ("A, C, the recommended one", "none", None),
    ("A, C sounds good", "set", "AC"),
]
bad = []
for a, cls, want in CASES:
    it, _ = item(a)
    got = k.item_pick_of(it)
    if got != (cls, None if want is None else k.set_text(list(want))):
        bad.append("%r: %s" % (a, got))
ok(not bad, "the set grammar: %d answers on a marked item read as the reference reader's%s"
   % (len(CASES), "" if not bad else " — " + "; ".join(bad)))
# an unmarked item: every one of them reads as the pick-one classifier, which never says `set`
moved = []
for a, _, _ in CASES:
    it, _ = item(a, rec="A", mark="")
    if k.item_pick_of(it) != k.pick_of(it["answer"], it["options"], it["shape"]) or k.item_pick(it) == "set":
        moved.append(a)
ok(not moved, "the same answers on an unmarked item read as pick_of without a mode, no `set` class%s"
   % (": %s" % moved if moved else ""))
for a, want in [("A, C", ("none", None)), ("A + C", ("none", None)), ("B", ("letter", "B")), ("none", ("none", None))]:
    it, _ = item(a, rec="A", mark="")
    ok(k.item_pick_of(it) == want, "unmarked %r reads %s, as before" % (a, want))
# a tool's take, closed harder: a chat tap's letters first, each ticked chip's whole label; a skipper's relay; yolo's take
labels = {l: lab for l, lab, _ in k.light_options({"options": item()[0]["options"], "recommended": None})}
tap = lambda body: k.CHAT_ANSWER % ("2026-11-30 10:00Z", body)   # noqa: E731
relay = lambda body: "Relayed from skipper-1 (skipper, 2026-11-30): " + body   # noqa: E731
for a, want, what in [
        (tap("A + C %s %s; %s" % (DASH, labels["A"], labels["C"])), ("set", "A + C"), "a tap of two chips, letters first"),
        (tap("B %s %s" % (DASH, labels["B"])), ("set", "B"), "a tap of one chip"),
        (tap("none %s None of these" % DASH), ("set", "none"), "a tap of the None chip"),
        (tap("A + C %s %s; %s\n\n**%s, 2026-11-30:** cap it" % (DASH, labels["A"], labels["C"], k.OWNER)),
         ("set", "A + C"), "a tap with the owner's signed note after it"),
        (tap("A + C %s %s" % (DASH, labels["A"])), ("none", None), "a tap whose labels miss a letter's chip"),
        (tap("C + A %s %s; %s" % (DASH, labels["C"], labels["A"])), ("none", None), "a tap out of listed order"),
        (tap("A %s %s, C %s %s" % (DASH, labels["A"], DASH, labels["C"])), ("none", None), "a chip per pick (today's misread)"),
        (tap("A + C %s do not ship" % DASH), ("none", None), "a tap with words for labels"),
        (tap("none %s None of these, really" % DASH), ("none", None), "a None chip with words after it"),
        (tap("none %s None of these (Recommended)" % DASH), ("set", "none"), "a None chip with its Recommended tag"),
        (tap("Other %s A + C" % DASH), ("set", "A + C"), "Other's typed words, by the set grammar"),
        (tap("Other %s %s, %s" % (DASH, labels["A"], labels["C"])), ("none", None),
         "Other's typed chip labels, no letters: no set (the reference reader's)"),
        (relay("A + C %s session s-1" % DASH), ("set", "A + C"), "a skipper's relay of a set"),
        (relay("none %s session s-1" % DASH), ("set", "none"), "a skipper's relay of none"),
        (relay("A, C %s session s-1" % DASH), ("none", None), "a relay not as tools write it"),
        (relay("A + C %s session s-1, but not yet" % DASH), ("none", None), "a relay with words after the session"),
        (relay("A + E %s session s-1" % DASH), ("none", None), "a relay naming an unlisted letter"),
        (k.YOLO_ANSWER % ("2026-11-30", "A + C"), ("set", "A + C"), "keel yolo's take of a recommended set"),
        (k.YOLO_ANSWER % ("2026-11-30", "A + C — the cheap pair"), ("set", "A + C"), "…with the recommendation's reason"),
        (k.YOLO_ANSWER % ("2026-11-30", "the cheap pair"), ("recommended", None), "…of a recommendation that is no set"),
        ('%s, in the managing session\'s chat, 2026-11-30, picked "%s":' % (k.OWNER, labels["B"]), ("set", "B"),
         "a chat relay's one picked chip, a set of one")]:
    it, _ = item(a)
    ok(k.item_pick_of(it) == want, "%s: %s" % (what, k.item_pick_of(it)))
# the landing review's round 1: the delegation record road refuses words that stand for letters on a marked item
for q, want in [("your call, all", ("none", None)), ("your call, a", ("none", None)), ("you decide, all of this", ("none", None)),
                ("up to you, all of that", ("none", None)), ("your call", ("recommended", None))]:
    it, _ = item('Delegated in chat, 2026-11-30: "%s"' % q)
    ok(k.item_pick_of(it) == want, "a delegation record %r on a marked item reads %s: %s" % (q, want, k.item_pick_of(it)))
# …and `I and J` or `A and C` are letters: the pronoun and article tests skip a joiner before a capital
ten = list("ABCDEFGHIJ")
ok(k._rec_set_of("I and J", ten) == ("I", "J") and k._rec_set_of("I + J", ten) == ("I", "J"),
   "a recommended set I and J reads I + J: %s" % (k._rec_set_of("I and J", ten),))
lead = [k._set_lead(r, article=True) for r in ("A and C", "A and B and D", "**A** and **C**", "A small fix first")]
ok([x and x[0] for x in lead] == [["A", "C"], ["A", "B", "D"], ["A", "C"], None],
   "lint's set lead reads A and C as two letters, A small fix as the article: %s" % lead)
# round 1: the pronoun I on an item of nine options; the mark written right under the Recommended line
nine = doc.replace("  - D — the nightly digest\n", "  - D — the nightly digest\n" + "".join(
    "  - %s — road %s\n" % (x, x.lower()) for x in "EFGHI"))
got = [k.item_pick_of(k.parse(nine % (MARK, "A + C", a))[1][0]) for a in ("I agree", "I approve", "A and I agree", "I")]
ok(got == [("none", None), ("none", None), ("set", "A"), ("set", "I")],
   "the pronoun I is no letter before a word (I agree; A and I agree names A), a lone I is: %s" % got)
it = k.parse((doc % ("", "A + C", "")).replace("  ➤ Recommended: A + C\n", "  ➤ Recommended: A + C\n  Pick: any\n"))[1][0]
ok(it.get("pick_mode") == "any" and it["recommended"] == "A + C" and k.rec_set(it) == ("A", "C"),
   "a mark right under the Recommended line marks the item and is no word of its pick: %r" % it["recommended"])
# round 1: lint's pick-one rule reads listed letters only, never the pronoun or the article
for rec in ("B, I think — cheapest", "B and A small fix", "C and E"):
    lines, items, _ = k.parse(doc % ("", rec, ""))
    e, _ = k.pick_lint(items[0], lines, k.fenced(lines))
    ok(not e, "lint: a pick-one recommendation %r names one option: %s" % (rec, e))
ok(k.EMBARK_REASONS.index("no set") == k.EMBARK_REASONS.index("no pick") + 1, "embark lists no set among the item reasons")
lines, items, _ = k.parse((doc % (MARK, "A + C", "")).replace("  ➤ Recommended: A + C\n\n", ""))
ok(k.item_pick_of(dict(items[0], answer=relay("A + C %s session s-1" % DASH))) == ("none", None),
   "an old-shape item (no Recommended line) reads no relay, as for a letter")
# intake: a set is a pick; a refusal reopens it, the reply naming the letters to type; a set after it is Picked.
new, report = k.merge(doc % (MARK, "A + C", ""), {"items": {"D1": "all of them"}}, today="2026-11-30")
ok(report["reopened"] == ["D1"] and "answers again with any of A, B, C, D joined by a plus (`A + B`), or `none`" in new,
   "intake reopens a refused set, naming the letters to type")
ok(any(k.NOPICK_RE.match(x) for x in new.split("\n")),
   "…on the no-pick reopen line every reader matches")
again, report = k.merge(new, {"items": {"D1": "A, C"}}, today="2026-11-30")
ok(not report["reopened"] and "> **Picked.** A + C" in again, "the owner's set after it is taken in: Picked. A + C")
new, report = k.merge(doc % (MARK, "A + C", ""), {"items": {"D1": "A + C"}}, today="2026-11-30")
it = k.parse(new)[1][0]
ok(not report["reopened"] and k.answered(it, k.parse(new)[0]) and k.item_pick(it) == "set", "a set at intake: answered, no reopen")
# the recommendation's readers
for rec, want_set, want_letter in [("A + C", ("A", "C"), ""), ("A, C", ("A", "C"), ""), ("C + A", ("A", "C"), ""),
                                   ("B", ("B",), "B"), ("B — the Mac only", ("B",), "B"), ("none", (), ""),
                                   ("A + C — the cheap pair", ("A", "C"), ""), ("A, then C", None, ""),
                                   ("A if the probe passes, else C", None, ""), ("all of them", None, ""),
                                   ("none until the probe runs", None, ""), ("A + E", None, "")]:
    it, _ = item(rec=rec)
    ok(k.rec_set(it) == want_set and k.pick_letter(it) == want_letter,
       "recommended %r: the set %s, the page's one letter %r" % (rec, k.rec_set(it), k.pick_letter(it)))
it, _ = item(rec="A, C", mark="")
ok(k.rec_set(it) is None and k.pick_letter(it) == "A", "unmarked, `A, C` stays the letter A, as before (lint errors on it)")
# the stand and the modes take a recommended set (D2-A), and refuse a marked item whose pick is no set
it, lines = item(rec="A + C")
ok(k.standable([it], lines)[0] == [it] and k.dnd_held(it, lines) is None and k.decision_tier(it, lines) == ("safe", ""),
   "a recommended set stands, and dnd and the tier take it as a letter")
it, lines = item(rec="A, then C")
ok(k.standable([it], lines)[1] == [["D1", "no set"]], "the stand refuses a pick-any item whose pick is no set")
ok("pick-any item whose pick is no set" in (k.dnd_held(it, lines) or ""), "…and dnd holds it")
ok(k.decision_tier(it, lines) == ("yours", "no set"), "…and its tier is yours")
memo = Path(os.environ["T"]) / "noset.md"
memo.write_text(doc % (MARK, "A, then C", ""))
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = k.yolo(memo, dry=True, today="2026-11-30")
ok(rc == 3 and "pick-any item whose pick is no set" in buf.getvalue(), "…and plain yolo stops on it, in a dry run")
before = memo.read_text()
with contextlib.redirect_stdout(io.StringIO()):
    rc = k.yolo(memo, today="2026-11-30")
ok(rc == 3 and memo.read_text() == before, "…and a real run stops there too, writing nothing")
memo.write_text(doc % (MARK, "A + C", ""))
with contextlib.redirect_stdout(io.StringIO()):
    rc = k.yolo(memo, today="2026-11-30")
it = k.parse(memo.read_text())[1][0]
ok(rc == 0 and k.item_pick_of(it) == ("set", "A + C"), "yolo takes a recommended set, and its take reads as the set")
# status and stats
memo.write_text(doc % (MARK, "A + C", "C, A"))
ok(k.pick_sets(memo) == {"D1": ["A", "C"]} and k.pick_status(memo)[0] == {"D1": "set"}, "status's sets and picks")
ok(k.pick_stats(memo) == {"kept": 1, "overruled": 0, "n4": 1, "o4": 0}, "pick_stats: the recommended set taken is kept")
memo.write_text(doc % (MARK, "A + C", "A + B"))
ok(k.pick_stats(memo) == {"kept": 0, "overruled": 1, "n4": 1, "o4": 1}, "pick_stats: A + B against A + C is overruled, never kept")
memo.write_text(doc % (MARK, "A + C", "none"))
ok(k.pick_sets(memo) == {"D1": []} and (k.pick_stats(memo) or {}).get("overruled") == 1, "the empty set: sets [], overruled")
for go in ("yes", "as recommended", "your call"):
    memo.write_text(doc % (MARK, "A + C", go))
    ok(k.pick_stats(memo) is None, "pick_stats: a go-ahead %r names no letter, left out as on an unmarked item" % go)
# R11: the unverified-claim check keeps every recommended letter's trade-offs row
nv = doc.replace("%s\n\n  Reversible", "  | | Gets | Costs | Outcome when |\n  | --- | --- | --- | --- |\n"
                 "  | A | x | y | landing |\n  | B | x | y | landing |\n  | C | x | rests on R2 | landing |\n"
                 "  | D | x | y | landing |\n\n%s\n\n  Reversible").replace(
    "\n---\n", "\n## Requirements\n\n- **R2 · must** — the gate is fast.\n\n## Not verified\n\n"
               "- R2: the gate's time on a loaded Mac.\n")
for rec, mark, n, what in [("A + C", MARK, 1, "a set naming C: C's row counts"), ("A + B", MARK, 0, "a set without C: C's row drops"),
                           ("A", "", 0, "unmarked A: C's row drops, as before"), ("C", "", 1, "unmarked C: C's row counts, as before")]:
    errs = [e for e in k.lint(nv % (mark, rec, ""))[0] if "not verified" in e]
    ok(len(errs) == n, "lint's unverified check, %s (%d)" % (what, len(errs)))
    if n:
        marked = "drop the item's `Pick: any` mark" in errs[0]
        ok(marked == bool(mark), "…its advice %s the mark's removal" % ("names" if mark else "never names"))
print("\n".join(out))
PY
KEEL="$B/keel" T="$T" python3 "$T/anyset.py" > "$T/anyset.out" 2>&1
sed 's/^/  /' "$T/anyset.out"
check "$(grep -c '^ok   ' "$T/anyset.out")" "91" "pick-any: every case as written"
lacks "$T/anyset.out" "FAIL" "  …and none failed"
lacks "$T/anyset.out" "Traceback" "  …and nothing raised"

echo "keel-answer-shapes S2: a raw set the owner commits on GitHub holds nothing; lint's dated rules"
A2="$T/anyrepo"; git init -q "$A2"; mkdir -p "$A2/docs"
cat > "$A2/docs/shares-2026-12-04.md" <<'EOF'
# Shares — which checks run where (design, 2026-11-30)

- **D1 — which shares run on a pull request**
  - A — the Linux share
  - B — the Mac share
  - C — the twin's gate

  | | Gets | Costs or risks | Outcome when |
  | --- | --- | --- | --- |
  | A | Linux cover | CI minutes | at the landing |
  | B | Mac cover | a runner | at the landing |
  | C | the twin | the gate's time | at the landing |

  Pick: any

  Reversible: yes

  ➤ Recommended: A + C

  ➤ Answer:

## Action plan — the steps

- **S1 — build it** — the work · session `worker` · after: D1 · status: not started
EOF
grep -v '^  Pick: any$' "$A2/docs/shares-2026-12-04.md" > "$A2/docs/plain-2026-12-04.md"
git -C "$A2" add -A; git -C "$A2" commit -qm "Docs: the design" -m "$AGENT"
# status --json reads a GitHub origin (locate()); --no-fetch reads the local ref, which models the published doc
git -C "$A2" remote add origin https://github.com/owner/any.git
ka() { (cd "$A2" && python3 "$B/keel" "$@"); }
box() {  # <file> <text>: the box's words
  python3 - "$A2/docs/$1" "$2" <<'PY'
import re, sys
p, a = sys.argv[1], sys.argv[2]
s = open(p).read()
s = re.sub(r"(  ➤ Answer:\n)(?:  .*\n)*", lambda m: m.group(1) + "  " + a + "\n", s, count=1)
open(p, "w").write(s)
PY
}
check "$(grep -c '^  Pick: any$' "$A2/docs/plain-2026-12-04.md")" "0" "the unmarked copy holds no mark"
box shares-2026-12-04.md "A, C"; box plain-2026-12-04.md "A, C"
GIT_COMMITTER_NAME=GitHub git -C "$A2" commit -qam "Update shares-2026-12-04.md"
git -C "$A2" update-ref refs/remotes/origin/main HEAD
ka held docs/shares-2026-12-04.md S1 > "$T/aheld.out" 2>&1; check "$?" "0" "a raw set the owner committed on GitHub, on a marked item: no hold"
ka held docs/plain-2026-12-04.md S1 > "$T/aheld.out" 2>&1; check "$?" "3" "…the same words on an unmarked item: held, as before"
ka status docs/shares-2026-12-04.md --json --no-fetch > "$T/astatus.out" 2>&1
has "$T/astatus.out" '"picks": {"D1": "set"}' "status --json: picks gives the class set"
has "$T/astatus.out" '"held": []' "…holds nothing"
has "$T/astatus.out" '"sets": {"D1": ["A", "C"]}' "…and sets gives its letters"
ka status docs/plain-2026-12-04.md --json --no-fetch > "$T/astatus.out" 2>&1
has "$T/astatus.out" '"picks": {"D1": "none"}' "an unmarked doc's status reads the same words as no pick"
lacks "$T/astatus.out" '"sets"' "an unmarked doc's status carries no sets key"
pj() { ka parse "docs/$1" | python3 -c 'import json,sys; i=json.load(sys.stdin)["items"][0]; print(i["pick"], i["pick_mode"], i["set"])'; }
check "$(pj shares-2026-12-04.md)" "set any ['A', 'C']" "keel parse: the class, the mode and the set"
check "$(pj plain-2026-12-04.md)" "none one None" "…an unmarked item's mode is one, and it has no set"
box shares-2026-12-04.md "AC"
GIT_COMMITTER_NAME=GitHub git -C "$A2" commit -qam "Update shares-2026-12-04.md"
ka held docs/shares-2026-12-04.md S1 > "$T/aheld.out" 2>&1; check "$?" "3" "letters run together on a marked item: no pick, held"
box shares-2026-12-04.md "A + C"
GIT_COMMITTER_NAME=GitHub git -C "$A2" commit -qam "Update shares-2026-12-04.md"
ka held docs/shares-2026-12-04.md S1 > "$T/aheld.out" 2>&1; check "$?" "0" "…the owner's set after it releases the hold"
# lint: the rules bind a doc dated PICK_SINCE or later, never an older one
cat > "$A2/docs/rules-2026-12-04.md" <<'EOF'
# Rules (design, 2026-11-30)

- **D1 — a marked set, written with a comma**
  - A — one
  - B — two
  - C — three

  Pick: any

  Reversible: yes

  ➤ Recommended: A, C

  ➤ Answer:

- **D2 — a marked item whose pick is an order**
  - A — one
  - B — two

  Pick: any

  Reversible: yes

  ➤ Recommended: A, then B

  ➤ Answer:

- **D3 — a pick-one item recommending two**
  - A — one
  - B — two

  Reversible: yes

  ➤ Recommended: A + B

  ➤ Answer:

- **D4 — a bad pick word on a pick-one item, five options, an order**
  - A — one
  - B — two
  - C — three
  - D — four
  - E — five

  Pick: some

  Reversible: yes

  ➤ Recommended: A, then C

  ➤ Answer:

- **D5 — every option, the plus**
  - A — one
  - B — two

  Pick: any

  Reversible: yes

  ➤ Recommended: A + B

  ➤ Answer:

- **D6 — a conditional on a pick-one item is no set**
  - A — one
  - B — two

  Reversible: yes

  ➤ Recommended: A and B if the probe passes, else B

  ➤ Answer:

- **D7 — one option under the mark**
  - A — one

  Pick: any

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

- **D8 — five options under the mark**
  - A — one
  - B — two
  - C — three
  - D — four
  - E — five

  Pick: any

  Reversible: yes

  ➤ Recommended: A + C

  ➤ Answer:
EOF
cp "$A2/docs/rules-2026-12-04.md" "$A2/docs/rules-2026-11-20.md"
git -C "$A2" add -A; git -C "$A2" commit -qm "Docs: rules" -m "$AGENT"
ka lint docs/rules-2026-12-04.md > "$T/alint.out" 2>&1; check "$?" "1" "lint fails a dated doc that breaks the pick-any rules"
has "$T/alint.out" "D1 (line 12): write the recommended set as \`A + C\` — a comma reads as its first letter alone" "…a warning on a comma in a recommended set"
has "$T/alint.out" "D2 (line 24): a pick-any item's ➤ Recommended: is its letters in listed order joined by a plus" "…an error on a marked pick that is no set"
has "$T/alint.out" "D3 (line 34): the recommendation 'A + B' names more than one option on a pick-one item" "…an error on an unmarked item led by a set"
has "$T/alint.out" "D4 (line 45): \`Pick: some\` is no pick mark" "…an error on a bad Pick word"
lacks "$T/alint.out" "D4 (line 49): the recommendation" "…never on an order, \"A, then C\""
has "$T/alint.out" "D5 (line 61): every option recommended" "…a warning on every option recommended"
lacks "$T/alint.out" "D6 (line 71): the recommendation" "…never on a conditional"
has "$T/alint.out" "D7 (line 75): \`Pick: any\` over 0 options — a set takes two to four" "…an error on one option under the mark (keel reads no option run of one)"
has "$T/alint.out" "D8 (line 86): \`Pick: any\` over 5 options — four at most" "…a warning past four options"
ka lint docs/rules-2026-11-20.md > "$T/alint.out" 2>&1
has "$T/alint.out" "D7 (line 76): option-shaped line is not read as an option" "a doc dated before PICK_SINCE: its older rules still read"
lacks "$T/alint.out" "pick" "  …and none of the pick-any rules (R2)"
lacks "$T/alint.out" "Pick" "  …not a word of them"

echo
[ $fails -eq 0 ] && echo "picks: all passed" || echo "picks: $fails failed"
exit $((fails > 0))
