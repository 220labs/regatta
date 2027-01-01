#!/usr/bin/env bash
# Tests for bin/helloworld — a throwaway private repo with a bare origin and a bare public twin,
# a scratch word list of made-up names; every scan pattern planted once on its own branch. No
# network, nothing outside a scratch dir.   bash modules/helloworld/tests/helloworld.sh
# publish's positive cases run under a pseudo-terminal (answer.py below; never tty.py, which
# shadows the stdlib module pty imports) with CLAUDECODE unset: the tool refuses an agent's shell
# and a stdin that is not a terminal, and these cases prove the path behind both refusals works.
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
set -u
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); T=$(cd "$T" && pwd -P); trap 'rm -rf "$T"' EXIT
# The core is this checkout's; the config dir, Claude Code's plugin registry and the old checkout
# are scratch, so no real word list, installed module or guard is read; the pre-push guard is
# wharf's own template (G30), found beside this module.
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(HELLOWORLD[A-Za-z0-9_]*\)=.*/\1/p; s/^\(OPENSOURCE[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset CLAUDE_UNATTENDED   # the other unattended marker, which the loop above never names (AGENTS.md's trap: a suite that tests attended behaviour)
export REGATTA_CONFIG="$T/config" CLAUDE_CONFIG_DIR="$T/cc"
mkdir -p "$T/config" "$T/cc"
fails=0
# local check(): dumps up to 20 lines of $T/out on failure (kept as variant of suite.sh)
check() { broke check "$@" && { fails=$((fails+1)); return; }; if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; sed 's/^/         | /' "$T/out" | head -20; fails=$((fails+1)); fi; }
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); fi; }
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

export HELLOWORLD_WORDLIST="$T/words.txt"
# The planted credentials, each assembled at run time: written whole in this file, a real-looking
# key stops GitHub's push protection (the twin's first publish, 2026-10-19), and the scan reads
# the source, so the gate still meets every one whole in the test's own tree.
K_ANT="sk-""ant-api03-abcdefghijklmnop"
K_GH="ghp""_abcdefghijklmnopqrstuvwxyz0123"
K_SKL="sk_""live_abcdefghijklmnopqrstuvwx"
K_RKL="rk_""live_abcdefghijklmnopqrstuvwx"
K_AWS="AKIA""ABCDEFGHIJKLMNOP"
K_GOO="AIza""SyA1234567890abcdefghijklmnopqrstu"
K_SLK="xoxb""-1234567890-abcdefghij"
K_PRV="-----BEGIN OPENSSH ""PRIVATE KEY-----"
K_OAI="sk-""proj-abcdefghijklmnopqrstuvwxyz0123"
K_OAE="sk-""proj-AbCdEfGhIjKlMnOpQrSt"
# One entry per category the real list holds: the house, household names, a machine, the
# employer, an account, a login dir, a person who may credit themselves, a short name, an address.
# A short entry needs at least one non-hex letter: `ED` matched a commit hash in a PR body (2026-10-18).
printf '# private words\nHarbourview\nMyLaptop\nZed Quill\nAna Bell\nOZ\nGartenstraße\nHarbourview house\nInitech\nzq-machine\n.claude-z\nprivate.example\n' > "$HELLOWORLD_WORDLIST"
R="$T/priv"; PUB="$T/public.git"
git init -q --bare -b main "$T/origin.git"; git init -q --bare -b main "$PUB"
git init -q -b main "$R"
git -C "$R" config user.name "Film Maker"; git -C "$R" config user.email maker@example.org
git -C "$R" config commit.gpgsign false
git -C "$R" remote add origin "$T/origin.git"
mkdir -p "$R/.helloworld" "$R/edl" "$R/scripts" "$R/docs" "$R/config"
printf '# Film\nContact: hello@example.org\nWith Zed Quill.\n' > "$R/README.md"
cat > "$R/edl/clean.yaml" <<'EOF'
# the clean edition
- machine:
    - {t: "09:29", who: "dispatch", text: "started by dispatch on MyLaptop at 09:29"}
    - {t: "09:30", who: "Max", text: "fix: the brief"}
- clip: A
  label: "10:31"
EOF
printf "import os\nWORK = os.environ['WORK']\n" > "$R/scripts/cut.py"
printf 'people:\n  - {name: "Zed Quill", role: driver, as_given: true}\n' > "$R/CREDITS.yaml"
printf 'lines: 3\n' > "$R/config/render.yaml"
printf 'Harbourview, at /Users/someone/film\n' > "$R/docs/private.md"
printf 'README.md\nedl/clean.yaml\nscripts/cut.py\nCREDITS.yaml\nconfig/render.yaml\n' > "$R/.helloworld/allowlist.txt"
printf '# text already in the film\nREADME.md:hello@example.org\nedl/clean.yaml:dispatch on MyLaptop\n' > "$R/.helloworld/exemptions.txt"
echo "$PUB" > "$R/.helloworld/remote"
git -C "$R" add -A; git -C "$R" commit -q -m base; git -C "$R" push -q origin main
# From here on, any push from the private repo leaves a line: where to, and the override.
printf '#!/bin/sh\necho "$2 GIT_PUSH_OK=${GIT_PUSH_OK:-unset}" >> "%s"\n' "$T/pushed" > "$R/.git/hooks/pre-push"
chmod +x "$R/.git/hooks/pre-push"

# Unmasked: inside an agent's shell (this check runs in one) private words print masked; one case
# below proves that, the rest read the words.
chk() { env -u CLAUDECODE python3 "$B/helloworld" check "$R" "$@" > "$T/out" 2>&1; echo $?; }
# branch <name> <file> <line>: main plus one line appended to <file>, allowlisted if new
# (never a file of the gate's own: a case that edits a list must not also publish it).
branch() {
  git -C "$R" checkout -q -B "$1" main
  mkdir -p "$(dirname "$R/$2")"; printf '%s\n' "$3" >> "$R/$2"
  case "$2" in .helloworld/*) ;; *) grep -qxF "$2" "$R/.helloworld/allowlist.txt" || echo "$2" >> "$R/.helloworld/allowlist.txt";; esac
  git -C "$R" add -A; git -C "$R" commit -q -m "$1"; git -C "$R" checkout -q main
}
# refused <name> <file> <line> <category>: the planted line is refused under that category.
refused() {
  branch "$1" "$2" "$3"
  check "$(chk --ref "$1")" 1 "$1: refused"
  has "$T/out" "$4" "  as $4"
}

echo "the baseline"
check "$(chk)" 0 "a clean tree at origin/main passes"
has "$T/out" 'exemption used: README.md: "hello@example.org" cleared 1' "  it prints each exemption it used, with what it cleared"
has "$T/out" 'exemption used: edl/clean.yaml: "dispatch on MyLaptop" cleared 1' "  the film's own words, in their own file"
has "$T/out" "allowlist 5 files" "  and the lists it read"
has "$T/out" "first publish" "  no public main yet: says so"
has "$T/out" "pending: all — the public repo has no main yet" "  pending (G3): all of it"
has "$T/out" "Nothing was pushed" "  and says nothing was pushed"
lacks "$T/out" "/Users/someone" "  a file outside the allowlist is not scanned (docs/private.md)"
check "$(chk --ref main)" 0 "--ref names another commit"

echo "the old names still read (opensource until 2026-10-18)"
git -C "$R" checkout -q -B oldconf main; git -C "$R" mv .helloworld .opensource; git -C "$R" commit -qm oldconf; git -C "$R" checkout -q main
check "$(chk --ref oldconf)" 0 "a ref with .opensource/ and no .helloworld/: its lists are read from there"
has "$T/out" "read from .opensource/, the old name — git mv .opensource .helloworld" "  with a note to rename it"
has "$T/out" "allowlist 5 files" "  the same lists"
refused oldself .helloworld/allowlist.txt '.opensource/remote' "the gate's own lists are never published"
check "$(HELLOWORLD_WORDLIST= OPENSOURCE_WORDLIST="$T/words.txt" chk)" 0 "the old variable, OPENSOURCE_WORDLIST: read"
has "$T/out" "word list $T/words.txt" "  that list"
mkdir -p "$T/config/helloworld" "$T/home/.config/opensource"; cp "$T/words.txt" "$T/config/helloworld/wordlist.txt"
check "$(env -u HELLOWORLD_WORDLIST HOME="$T/home" python3 "$B/helloworld" check "$R" > "$T/out" 2>&1; echo $?)" 0 "no variable: the config dir's helloworld/wordlist.txt"
has "$T/out" "word list $T/config/helloworld/wordlist.txt" "  that list"
rm -r "$T/config/helloworld"; cp "$T/words.txt" "$T/home/.config/opensource/wordlist.txt"
check "$(env -u HELLOWORLD_WORDLIST HOME="$T/home" python3 "$B/helloworld" check "$R" > "$T/out" 2>&1; echo $?)" 0 "neither: the old default in the home folder"
has "$T/out" "word list $T/home/.config/opensource/wordlist.txt" "  that list"
mkdir -p "$T/config/helloworld"; ln -s "$T/drive-not-synced/wordlist.txt" "$T/config/helloworld/wordlist.txt"
check "$(env -u HELLOWORLD_WORDLIST HOME="$T/home" python3 "$B/helloworld" check "$R" > "$T/out" 2>&1; echo $?)" 2 "the config dir's list a broken link, the old one present: refused, not the old list"
has "$T/out" "no private word list at $T/config/helloworld/wordlist.txt" "  naming the broken one"
rm -r "$T/config/helloworld"
check "$(env -u HELLOWORLD_WORDLIST HOME="$T/nohome" python3 "$B/helloworld" check "$R" > "$T/out" 2>&1; echo $?)" 2 "no list anywhere: refused"
has "$T/out" "no private word list at $T/config/helloworld/wordlist.txt" "  naming the new default"
git init -q "$T/gd"
gitdir() { python3 -c '
import importlib.machinery as m, importlib.util as u, sys
from pathlib import Path
sp = u.spec_from_loader("helloworld", m.SourceFileLoader("helloworld", sys.argv[1]))
mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
print(mod.log_path(Path(sys.argv[2])))' "$B/helloworld" "$T/gd"; }
check "$(gitdir)" "$T/gd/.git/helloworld/PUBLISHED.md" "a fresh clone keeps its log in <git dir>/helloworld/"
mkdir -p "$T/gd/.git/opensource"
check "$(gitdir)" "$T/gd/.git/opensource/PUBLISHED.md" "  one that published before the rename: <git dir>/opensource/, read as it is"
mkdir -p "$T/gd/.git/helloworld"
check "$(gitdir)" "$T/gd/.git/helloworld/PUBLISHED.md" "  once <git dir>/helloworld/ exists, that"
# S3's counts and the report's masking, on hand-made plans: the suite's spans have no tail of folds
# and no undone fold (S3 finish review, 2026-10-21). The address is assembled, as the credentials are.
s3unit() { CLAUDECODE=1 python3 -c '
import importlib.machinery as m, importlib.util as u, sys
sp = u.spec_from_loader("helloworld", m.SourceFileLoader("helloworld", sys.argv[1]))
mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
def st(k, sha, folded=()):
    return dict(kind=k, sha=sha, why="", reworded=None, folded=[dict(sha=f) for f in folded])
def counts(*steps):
    n = mod.replay_counts(dict(steps=list(steps)))
    return "%d up, %d folded, %d pending" % (n["commits"], n["folded"], n["pending"])
if sys.argv[2] == "tail":
    print(counts(st("commit", "X"), st("fold", "A"), st("fold", "B"), st("tail", "B", ["A"])))
elif sys.argv[2] == "undone":
    print(counts(st("commit", "X"), st("fold", "A"), st("private", "B"), st("commit", "C")))
else:
    print(mod.hide("Tool: t = " + sys.argv[3] + " for ann" + "@" + "example.org on Harbourview",
                   mod.words_regex(["Harbourview"])))' "$B/helloworld" "$@"; }
check "$(s3unit tail)" "2 up, 1 folded, 3 pending" "a tail of folds: the last goes up as the tail, counted once"
check "$(s3unit undone)" "2 up, 0 folded, 2 pending" "a fold a private-only commit undid: neither folded nor pending"
check "$(s3unit hide "$K_GH")" "Tool: t = gh… for an… on Ha…" "a replaced subject in the report: credential, address and word masked as they print"

echo "each pattern, planted once"
refused machine   scripts/cut.py "p = '/Users/someone/film'"                 "machine path — /Users/someone"
refused home      scripts/cut.py "W = '~/Movies/220/work'"                   "home path — ~/M"
refused drive     scripts/cut.py "d = 'GoogleDrive-x/Shared drives/data'"    "Drive or scratchpad path — GoogleDrive-"
refused scratch   scripts/cut.py "# notes in the scratchpad"                 "Drive or scratchpad path — scratchpad"
refused lan       scripts/cut.py "host = '192.168.1.20'"                     "LAN address — 192.168.1.20"
refused email     scripts/cut.py "# by someone@example.com"                  "e-mail address — someone@example.com"
refused session   scripts/cut.py "# https://claude.ai/code/session_01UUNBmp" "session link — claude.ai/code/session"
refused trailer   scripts/cut.py "Claude-Session: x"                         "session link — Claude-Session"
refused cred      scripts/cut.py "key = '$K_ANT'"     "credential — sk…"
lacks "$T/out" "abcdefghijklmnop" "  a credential is printed masked"
refused ghtoken   scripts/cut.py "t = '$K_GH'"  "credential — gh…"
refused word      scripts/cut.py "# from the Harbourview house"               "private word — Harbourview"
refused wordcase  scripts/cut.py "# HARBOURVIEW-smart-home"                   "private word — HARBOURVIEW"
refused uncredit  README.md      "Thanks to Ana Bell."                       "private word — Ana Bell"
refused filename  docs/mylaptop-notes.md "clean"                             "docs/mylaptop-notes.md (its path): private word"
refused fileunder docs/mylaptop_notes.md "clean"                             "docs/mylaptop_notes.md (its path): private word"
refused snake     scripts/cut.py "HARBOURVIEW_HOME = 1"                       "private word — HARBOURVIEW"
refused camel     scripts/cut.py "harbourviewHost = 1"                        "private word — harbourview"
refused digit     scripts/cut.py "host = 'mylaptop2'"                        "private word — mylaptop"
refused wrapped   README.md      "Thanks to Ana"$'\n'"Bell, for the drive."   "README.md:4: private word — Ana Bell"
refused nbsp      README.md      "Thanks to Ana"$'\xc2\xa0'"Bell."          "private word — Ana Bell"
refused homevar   scripts/cut.py 'cd $HOME/projects'                         "home path — \$HOME/"
refused lanstop   README.md      "It runs at 192.168.1.50."                  "LAN address — 192.168.1.50"
refused skproj    scripts/cut.py "OPENAI_API_KEY=$K_OAE" "credential — AP…"
refused sklive    scripts/cut.py "k = '$K_SKL'"    "credential — sk…"
refused unquoted  config/render.yaml "password: hunter2hunter2"              "credential — pa…"
refused cctld     README.md      "Write to founder@company.sh."              "e-mail address — founder@company.sh"
refused qsymbol   scripts/cut.py 'password = "p@ssw0rd!x9"'                "credential — pa…"
refused edsnake   scripts/cut.py "OZ_home = 1"                               "private word — OZ"
refused eddigit   scripts/cut.py "kid = 'OZ2'"                               "private word — OZ"
refused eszett    README.md      "Gartenstraße 5"                            "private word — Gartenstraße"
# The PR mode's review (2026-10-09): every category of the word list, and the wider shapes, each
# planted once. A credential prints its first two characters only.
refused employer  scripts/cut.py "# written at Initech"                      "private word — Initech"
refused account   scripts/cut.py "# pushed as zq-machine"                    "private word — zq-machine"
refused logindir  scripts/cut.py "# CLAUDE_CONFIG_DIR=.claude-z"             "private word — .claude-z"
refused allowed   scripts/cut.py "# mail hello@example.org"                  "scripts/cut.py:3: e-mail address — hello@example.org"
refused cgnat     scripts/cut.py "host = '100.101.102.103'"                  "LAN address — 100.101.102.103"
refused linklocal scripts/cut.py "host = '169.254.10.20'"                    "LAN address — 169.254.10.20"
refused ula       scripts/cut.py "host = 'fd7a:115c:a1e0::1'"                "LAN address — fd7a:115c:a1e0::1"
refused v6link    scripts/cut.py "host = 'fe80::1ff:fe23:4567:890a'"         "LAN address — fe80::1ff:fe23:4567:890a"
refused lanhost   scripts/cut.py "url = 'http://homeassistant.local:8123'"   "LAN host name — homeassistant.local"
refused lanstop2  README.md      "The NAS answers at tower.lan."             "LAN host name — tower.lan"
refused homearpa  scripts/cut.py "url = 'http://nas.home.arpa/x'"            "LAN host name — nas.home.arpa"
refused tailnet   scripts/cut.py "url = 'https://studio.tail1234.ts.net/'"   "LAN host name — studio.tail1234.ts.net"
refused dataimg   README.md      '![x](data:image/png;base64,iVBORw0KGgo)'   "embedded data — data:image/png;base64,"
refused dataparam README.md      '![x](data:image/png;charset=utf-8;base64,iVBO)' "embedded data"
refused dataaudio README.md      '<audio src="data:audio/mp4;base64,AAAA">'  "embedded data — data:audio/mp4;base64,"
refused lantick   README.md      'See `tower.local` for the NAS.'            "LAN host name — tower.local"
refused lanangle  README.md      '<http://nas.lan>'                          "LAN host name — nas.lan"
refused lanquery  README.md      'Is it at tower.lan?'                       "LAN host name — tower.lan"
refused aws       scripts/cut.py "# $K_AWS"                    "credential — AK…"
refused google    scripts/cut.py "# $K_GOO"   "credential — AI…"
refused slack     scripts/cut.py "# $K_SLK"              "credential — xo…"
refused ghpat     scripts/cut.py "# github_pat_11ABCDEFG0123456789abcdef"     "credential — gi…"
refused privkey   scripts/cut.py "$K_PRV"       "credential — --…"
refused homebrace scripts/cut.py 'cd ${HOME}/projects'                       "home path — \${HOME}/"
branch identifiers scripts/cut.py $'def run_task1_processing_pipeline(): pass
def test_risk_test_cases_for_portfolio(): pass
mask1_threshold_values_list = 1'
check "$(chk --ref identifiers)" 0 "a vendor shape needs a left edge: task1_, risk_test_ and mask1_ inside identifiers pass"
refused jwt       scripts/cut.py "t = eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fw" "credential — ey…"
refused telegram  scripts/cut.py "# bot 123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw" "credential — 12…"
refused porkbunpk scripts/cut.py "# pk1_0123456789abcdef0123456789abcdef"    "credential — pk…"
refused porkbunsk scripts/cut.py "# sk1_0123456789abcdef0123456789abcdef"    "credential — sk…"
refused skprojbare scripts/cut.py "k = '$K_OAI'" "credential — sk…"
refused stripebare scripts/cut.py "# $K_RKL"        "credential — rk…"
refused unquotedenv scripts/cut.py "API_KEY=abcd1234efgh5678ijkl"            "credential — AP…"
branch threadlocal scripts/cut.py "store = threading.local()"
check "$(chk --ref threadlocal)" 0 "python's threading.local() is not a LAN host name"
printf 'Harbourview  # the house\n' > "$T/words-comment.txt"
check "$(HELLOWORLD_WORDLIST="$T/words-comment.txt" chk --ref word)" 1 "a trailing comment in the word list is stripped, not matched as part of the word"
has "$T/out" "private word — Harbourview" "  the word still hits"
printf 'Harbourview#house\n' > "$T/words-hash.txt"
check "$(HELLOWORLD_WORDLIST="$T/words-hash.txt" chk)" 2 "a '#' left inside a word-list entry: refused, it would never match"
has "$T/out" "a comment goes on its own line" "  and said, without printing the entry"
lacks "$T/out" "Harbourview#house" "  the entry itself never printed"
branch fred scripts/cut.py "# Dozen, cozy, and a flask-sqlalchemy-extension"
check "$(chk --ref fred)" 0 "a short entry needs non-letters around it (Dozen, cozy), and sk- needs a left edge"
git -C "$R" checkout -q -B overlap main; echo "Harbourview house" >> "$R/README.md"
echo "README.md:Harbourview" >> "$R/.helloworld/exemptions.txt"; git -C "$R" commit -qam overlap; git -C "$R" checkout -q main
check "$(chk --ref overlap)" 1 "overlapping entries are each found: an exemption for one leaves the other"
has "$T/out" "private word — Harbourview house" "  Harbourview house still refused"
branch codetoken scripts/cut.py "token = os.environ.get('TOKEN')"
check "$(chk --ref codetoken)" 0 "a credential name assigned from code (os.environ.get) is not a secret"
git -C "$R" checkout -q -B binary main; printf '\377\376\000x' > "$R/scripts/blob.bin"; echo scripts/blob.bin >> "$R/.helloworld/allowlist.txt"
git -C "$R" add -A; git -C "$R" commit -q -m binary; git -C "$R" checkout -q main
check "$(chk --ref binary)" 1 "a file that is not UTF-8 text: refused"
has "$T/out" "not UTF-8 text" "  as not UTF-8 text"
branch fname scripts/cut.py "# see IMG_5814@496.json"
check "$(chk --ref fname)" 0 "a file name with an @ (IMG_5814@496.json) is not an address"
branch credited README.md "Driven by Zed Quill."
check "$(chk --ref credited)" 0 "a word-list name that CREDITS.yaml credits passes"
git -C "$R" checkout -q -B credblock main
printf 'people:\n  # name: Ana Bell (asked, not yet)\n  - name: Zed Quill\n    role: driver\nplace:\n  - {name: Harbourview}\n' > "$R/CREDITS.yaml"
printf 'Zed Quill drove. Ana Bell waved. Harbourview.\n' >> "$R/README.md"
git -C "$R" commit -qam credblock; git -C "$R" checkout -q main
check "$(chk --ref credblock)" 1 "credits: a block-style name counts, a comment and a name outside people: do not"
lacks "$T/out" "Zed Quill" "  Zed Quill (block style) passes"
has "$T/out" "private word — Ana Bell" "  a commented-out credit is no credit"
has "$T/out" "README.md:4: private word — Harbourview" "  a name: outside people: is no credit"
git -C "$R" checkout -q -B credaddr main
printf '  - {name: "zed@gmail.com"}\n  - {name: "Ana"}\n' >> "$R/CREDITS.yaml"
printf 'Mail zed@gmail.com. Thanks Ana Bell.\n' >> "$R/README.md"
git -C "$R" commit -qam credaddr; git -C "$R" checkout -q main
check "$(chk --ref credaddr)" 1 "a credit hides no address and no longer name"
has "$T/out" "README.md:4: e-mail address — zed@gmail.com" "  the credited address is still refused in README.md"
has "$T/out" "private word — Ana Bell" "  a credited \"Ana\" does not pass Ana Bell"
git -C "$R" checkout -q -B part main; echo '  - {name: "Harb"}' >> "$R/CREDITS.yaml"; echo "Harbourview" >> "$R/README.md"
git -C "$R" commit -qam part; git -C "$R" checkout -q main
check "$(chk --ref part)" 1 "a credited name hides only itself, whole: \"Harb\" does not pass Harbourview"
has "$T/out" "README.md:4: private word — Harbourview" "  refused as the private word"

echo "exemptions: only in the named file, only the exact string"
refused elsewhere scripts/cut.py "# dispatch on MyLaptop"                    "scripts/cut.py:3: private word — MyLaptop"
git -C "$R" checkout -q -B exsub main
printf 'Mail me@private.example. Harbourview.\n' >> "$R/README.md"
printf 'README.md:@\nREADME.md:Harb\n' >> "$R/.helloworld/exemptions.txt"
git -C "$R" commit -qam exsub; git -C "$R" checkout -q main
check "$(chk --ref exsub)" 1 "an exemption that is a part of a finding clears nothing"
has "$T/out" "e-mail address — me@private.example" "  README.md:@ does not clear an address"
has "$T/out" "private word — Harbourview" "  README.md:Harb does not clear Harbourview"
has "$T/out" "exemption: README.md:@ — clears no finding in README.md" "  and an exemption that clears nothing is refused"
refused bare      edl/clean.yaml "# MyLaptop alone"                          "edl/clean.yaml:7: private word — MyLaptop"
git -C "$R" checkout -q -B excase main
sed 's/dispatch on MyLaptop/dispatch on mylaptop/' "$R/.helloworld/exemptions.txt" > "$T/ex" && cp "$T/ex" "$R/.helloworld/exemptions.txt"
git -C "$R" commit -qam excase; git -C "$R" checkout -q main
check "$(chk --ref excase)" 1 "an exemption whose exact string is not in its file: refused"
has "$T/out" "exemption: edl/clean.yaml:dispatch on mylaptop — the string is not in edl/clean.yaml" "  and named"
has "$T/out" "private word — MyLaptop" "  the hit it would have covered is refused too"
branch exother .helloworld/exemptions.txt "docs/private.md:Harbourview"
check "$(chk --ref exother)" 1 "an exemption naming a file that is not published: refused"
has "$T/out" "docs/private.md is not published" "  and named"

echo "cut lists: the people's words never go public"
refused lines  edl/clean.yaml '  lines: [{t: 1.0, text: "a spoken line"}]'   "edl/clean.yaml:7: people's words in a cut list"
refused fix    edl/clean.yaml '  fix: {"wisper": "whisper"}'                 "people's words in a cut list — fix:"
lacks "$T/out" "wisper" "  the finding prints the key, never the words"
refused quoted edl/clean.yaml '  "lines": [x]'                              "people's words in a cut list"
refused squote edl/clean.yaml "  'fix': {a: b}"                             "people's words in a cut list"
refused nested edl/clean.yaml '- - lines: [x]'                              "people's words in a cut list"
refused jsonflow edl/clean.yaml '- {"clip": "B", "lines": [{"text": "x"}]}' "people's words in a cut list"
refused edljson edl/cut.json '{"items": [{"lines": ["x"]}]}'                "people's words in a cut list"
refused flow   edl/clean.yaml '- {clip: B, in: 1, lines: [x]}'               "people's words in a cut list"
git -C "$R" checkout -q -B exlines lines; echo 'edl/clean.yaml:lines:' >> "$R/.helloworld/exemptions.txt"
git -C "$R" commit -qam exlines; git -C "$R" checkout -q main
check "$(chk --ref exlines)" 1 "an exemption does not reach a lines: key"
has "$T/out" "people's words in a cut list" "  still refused as the people's words"
check "$(chk --ref main)" 0 "a lines: key outside edl/ (config/render.yaml) and a quoted \"fix:\" pass"

echo "the allowlist: files, one by one"
refused glob     .helloworld/allowlist.txt 'scripts/*.py'      "allowlist: scripts/*.py: a glob"
refused folder   .helloworld/allowlist.txt 'scripts'           "allowlist: scripts: a folder"
refused missing  .helloworld/allowlist.txt 'nope.md'           "allowlist: nope.md: not in the tree"
refused itself   .helloworld/allowlist.txt '.helloworld/remote' "the gate's own lists are never published"

echo "inside an agent's shell, private words and addresses print masked"
branch masked README.md "Harbourview, and mail to someone@example.com"
CLAUDECODE=1 python3 "$B/helloworld" check "$R" --ref masked > "$T/out" 2>&1
check "$?" 1 "refused as before"
has "$T/out" "private word — Ha…" "  the word masked"
has "$T/out" "e-mail address — so…" "  the address masked"
lacks "$T/out" "Harbourview" "  the word itself never printed"
branch maskpath docs/mylaptop-notes.md "see /Users/harbourview/film"
CLAUDECODE=1 python3 "$B/helloworld" check "$R" --ref maskpath > "$T/out" 2>&1
lacks "$T/out" "mylaptop" "  nor in a file's path"
lacks "$T/out" "/Users/harbourview" "  nor inside a machine-path finding"

echo "setup errors"
git -C "$R" checkout -q -B noallow main; printf '# nothing yet\n' > "$R/.helloworld/allowlist.txt"
git -C "$R" commit -qam noallow; git -C "$R" checkout -q main
check "$(chk --ref noallow)" 2 "an allowlist that names no file: refused, not an empty tree"
has "$T/out" "names no file" "  and said"
HELLOWORLD_WORDLIST="$T/none.txt" python3 "$B/helloworld" check "$R" > "$T/out" 2>&1
check "$?" 2 "no private word list: refused, nothing scanned"
has "$T/out" "no private word list" "  and said"
git init -q -b main "$T/plain" && git -C "$T/plain" -c user.name="Film Maker" -c user.email=maker@example.org \
  -c commit.gpgsign=false commit -q --allow-empty -m x || exit 1
python3 "$B/helloworld" check "$T/plain" --ref main > "$T/out" 2>&1
check "$?" 2 "a repo without .helloworld/: refused"
has "$T/out" "has not opted in" "  and said"
git -C "$R" checkout -q -B ownremote main; echo "file://$T/origin.git/" > "$R/.helloworld/remote"
git -C "$R" commit -qam ownremote; git -C "$R" checkout -q main
check "$(chk --ref ownremote)" 2 "a remote that is the private repo's own origin: refused"
has "$T/out" "one of this repo's own remotes" "  and said"

echo "check never pushes"
check "$(git -C "$PUB" for-each-ref | wc -l | tr -d ' ')" 0 "after every check above, the public repo has no refs"
check "$([ -e "$T/pushed" ] && echo pushed || echo none)" none "  and the private repo's pre-push never ran"

echo "publish: the owner's terminal only"
cat > "$T/answer.py" <<'EOF'
# answer.py <answer> <cmd>…: run cmd under a pseudo-terminal, type <answer> at the name prompt.
import os, pty, select, sys
answer, cmd = sys.argv[1], sys.argv[2:]
pid, fd = pty.fork()
if pid == 0:
    os.execvp(cmd[0], cmd)
out, sent = b"", False
while True:
    try:
        ready, _, _ = select.select([fd], [], [], 60)
        chunk = os.read(fd, 4096) if ready else b""
    except OSError:
        chunk = b""
    if not chunk:
        break
    out += chunk
    if not sent and b"Type the public repo" in out:
        os.write(fd, (answer + "\n").encode()); sent = True
_, status = os.waitpid(pid, 0)
sys.stdout.write(out.decode(errors="replace"))
sys.exit(os.waitstatus_to_exitcode(status))
EOF
pub() { local a=$1; shift; python3 "$T/answer.py" "$a" env -u CLAUDECODE python3 "$B/helloworld" publish "$R" "$@" > "$T/out" 2>&1; echo $?; }
pubmain() { git -C "$PUB" rev-parse -q --verify refs/heads/main || echo none; }
CLAUDECODE=1 python3 "$B/helloworld" publish "$R" > "$T/out" 2>&1
check "$?" 2 "publish with CLAUDECODE set: refused"
has "$T/out" "CLAUDECODE is set" "  and said why"
env -u CLAUDECODE python3 "$B/helloworld" publish "$R" < /dev/null > "$T/out" 2>&1
check "$?" 2 "publish without a terminal on stdin: refused"
has "$T/out" "not a terminal" "  and said why"
NAME="$(basename "$T" | tr 'A-Z' 'a-z')/public"
check "$(pub public)" 2 "the repo's last segment alone is not its name: not published"
check "$(pub wrong-name)" 2 "the wrong name typed back: not published"
has "$T/out" "the name did not match" "  and said"
check "$(pubmain)" none "  nothing reached the public repo"
check "$([ -e "$T/pushed" ] && echo pushed || echo none)" none "  and nothing was pushed at all"

check "$(TZ=America/Los_Angeles pub "$NAME")" 0 "the right name typed back: published"
P1=$(pubmain)
has "$T/out" "Published ${P1:0:7}" "  it names the commit it read back from the public repo"
check "$(git -C "$PUB" ls-tree -r --name-only main | tr '\n' ' ')" \
      "CREDITS.yaml README.md config/render.yaml edl/clean.yaml scripts/cut.py " "  the public tree is the allowlist, nothing else"
check "$(git -C "$PUB" rev-list --count main)" 1 "  the first publish is an orphan: one commit, no history"
check "$(git -C "$PUB" log -1 --format=%B main | head -1)" "Published $(TZ=UTC date +%F)" "  with the default message, its date the UTC one"
has "$T/pushed" "$PUB GIT_PUSH_OK=1" "  pushed through the repo's own pre-push, with GIT_PUSH_OK=1"
has "$R/.git/helloworld/PUBLISHED.md" "$P1 $PUB" "  logged in the git dir, not the working tree"
check "$(git -C "$PUB" log -1 --format='%ai|%ci' main | grep -c '+0000|.*+0000')" 1 "  both dates in UTC: no time zone goes public"
has "$T/out" "author: Film Maker <maker@example.org>" "  both identities shown"
# The public repo's DCO check wants a Signed-off-by equal to the commit's author (220-film's
# public-check.yml): the trailer is read from the commit as git parses it, not grepped.
signoff() { git -C "$1" log -1 --format='%(trailers:key=Signed-off-by,valueonly,separator=%x2C)' "$2" | sed '/^$/d'; }
check "$(signoff "$PUB" main)" "$(git -C "$PUB" log -1 --format='%an <%ae>' main)" "  exactly one Signed-off-by, equal to the commit's author"
check "$(git -C "$PUB" log -1 --format=%B main | grep -c '^Signed-off-by:')" 1 "  and one line of it"
has "$T/out" "trailer: Signed-off-by: Film Maker <maker@example.org>" "  the preview shows the trailer before the name is asked"

check "$(git -C "$R" status --porcelain | wc -l | tr -d ' ')" 0 "  and the working tree stays clean"

check "$(pub "$NAME")" 0 "publish with nothing new: exits clean"
has "$T/out" "nothing — the public main already has exactly this tree" "  and says so"
check "$(pubmain)" "$P1" "  without a push"

git -C "$R" checkout -q -B badmain main; echo "# Harbourview" >> "$R/scripts/cut.py"; git -C "$R" commit -qam bad
git -C "$R" push -q -f origin badmain:main 2>/dev/null
check "$(pub "$NAME")" 1 "a hit on origin/main: publish refuses"
lacks "$T/out" "Type the public repo" "  before asking for the name"
check "$(pubmain)" "$P1" "  and the public main is unchanged"
git -C "$R" push -q -f origin main:main 2>/dev/null; git -C "$R" checkout -q main

check "$(pub "$NAME" -m 'From MyLaptop, with love')" 1 "a private word in the commit message: refused"
has "$T/out" "commit message:1: private word — MyLaptop" "  the message is scanned too"
check "$(GIT_AUTHOR_NAME='Harbourview Bot' pub "$NAME")" 1 "a private word in the author identity: refused"
has "$T/out" "commit author: private word — Harbourview" "  the identities are scanned too"

# A credit merged on GitHub: the public main moves past the last publish.
git clone -q "$PUB" "$T/gh"; git -C "$T/gh" config user.name gh; git -C "$T/gh" config user.email 7+gh@users.noreply.github.com
echo "  - {name: \"New Person\"}" >> "$T/gh/CREDITS.yaml"; git -C "$T/gh" commit -qam "A credit"; git -C "$T/gh" push -q origin main
P2=$(pubmain)
echo "With Zed Quill and friends." >> "$R/README.md"; git -C "$R" commit -qam more; git -C "$R" push -q origin main
check "$(pub "$NAME" -m 'Second cut')" 0 "a later publish: published"
check "$(git -C "$PUB" log -1 --format=%B main | grep -c '^Signed-off-by:')" 1 "  that commit too carries one Signed-off-by"
P3=$(pubmain)
# signed_off alone (a message carrying the trailer is refused by the message scan, its address
# being an address; the helper still must not double one): the same trailer, any case, is kept once.
check "$(python3 -c '
import importlib.machinery as m, importlib.util as u, sys
sp = u.spec_from_loader("helloworld", m.SourceFileLoader("helloworld", sys.argv[1]))
mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
ids = [("author", "A B <a@b.c>"), ("committer", "C D <c@d.e>")]
once = mod.signed_off("T", ids)
print(once.count("Signed-off-by:"), mod.signed_off(once, ids) == once, mod.signed_off("T\n\nsigned-off-by: a b <A@b.c>", ids).count("-by:"), mod.signed_off("T", []) == "T")
' "$B/helloworld")" "1 True 1 True" "signed_off: one trailer, the author's, not doubled in any case, none without an author"
has "$T/out" "is not the last publish logged here" "  it says the public main moved since the last publish"
has "$T/out" "CREDITS.yaml" "  and the diff shows what this tree does to the merged credit"
check "$(git -C "$PUB" rev-parse "$P3^")" "$P2" "  a child of the public main: a fast-forward, no force"

echo "check after a publish"
check "$(chk)" 0 "check passes"
has "$T/out" "nothing — the public main already has exactly this tree" "  and diffs against the public repo"
has "$T/out" "pending: 0 commits — the public main has exactly this tree" "  pending (G3): none"
check "$(git -C "$R" for-each-ref refs/helloworld | wc -l | tr -d ' ')" 0 "  after check and publish fetched the public main, no ref of the gate's own"

echo "the public history: identities GitHub or a contributor wrote, not the gate"
# Stand-ins only. The incident's shape: a squash commit GitHub authored with the merging account's
# own address (here stand-in@private.example, on the scratch word list), the publishing identity in
# a Signed-off-by, the gate blind because it scanned the tree and its own commit alone.
PUBID="Film Maker <maker@example.org>"
GHC="GitHub <noreply@github.com>"
# hist <name> [branch]: a bare "public" repo $T/<name>.git and a work clone of it, on that branch.
hist() {
  git init -q --bare -b main "$T/$1.git"; git init -q -b "${2:-main}" "$T/$1.work"; git -C "$T/$1.work" remote add origin "$T/$1.git"
  git -C "$T/$1.work" config user.name "Film Maker"; git -C "$T/$1.work" config user.email maker@example.org
}
addr() { local v="${1##*<}"; echo "${v%>}"; }
# hc <name> <author> <committer> <message> [date]: an empty commit with those identities ("Name <addr>").
hc() {
  env GIT_AUTHOR_NAME="${2%% <*}" GIT_AUTHOR_EMAIL="$(addr "$2")" GIT_COMMITTER_NAME="${3%% <*}" GIT_COMMITTER_EMAIL="$(addr "$3")" \
    ${5:+"GIT_AUTHOR_DATE=$5" "GIT_COMMITTER_DATE=$5"} \
    git -C "$T/$1.work" -c commit.gpgsign=false commit -q --allow-empty -m "$4" 2>/dev/null
}
# hpush <name>: send every branch and tag of the work clone to its scratch bare repo.
hpush() { git -C "$T/$1.work" push -q origin --all; git -C "$T/$1.work" push -q origin --tags; }
# histbranch <name> [identities]: the private branch hist-<name> whose .helloworld/remote is the bare
# repo of that name ($HB_REMOTE: another), and with a second argument its .helloworld/identities.
histbranch() {
  git -C "$R" checkout -q -B "hist-$1" main; echo "$T/${HB_REMOTE:-$1}.git" > "$R/.helloworld/remote"
  [ -n "${2:-}" ] && printf '%s\n' "$2" > "$R/.helloworld/identities"
  git -C "$R" add -A; git -C "$R" commit -qm "hist $1"; git -C "$R" checkout -q main
}
snap() { git -C "$T/leak.git" for-each-ref --format='%(refname) %(objectname)'; git -C "$R" for-each-ref --format='%(refname) %(objectname)'; }

hist leak
hc leak "$PUBID" "$GHC" "Initial work"
hc leak "Someone <stand-in@private.example>" "$GHC" $'Publish\n\nSigned-off-by: '"$PUBID"
hpush leak; histbranch leak
LEAK_SHA=$(git -C "$T/leak.work" rev-parse --short=7 HEAD)
SNAP=$(snap)
check "$(chk --ref hist-leak)" 1 "a squash commit GitHub authored with a private address: refused"
has "$T/out" "history $LEAK_SHA author: e-mail address — stand-in@private.example" "  as the author of that commit, by its short sha"
lacks "$T/out" "history $LEAK_SHA committer: e-mail" "  GitHub's noreply committer passes"
has "$T/out" "hard push, which is the owner's" "  and the remedy is named in one line"
has "$T/out" "WARNING: identities from this machine's git config" "  with no .helloworld/identities, it says whose config it fell back on"
check "$(env CLAUDECODE=1 python3 "$B/helloworld" check "$R" --ref hist-leak > "$T/out" 2>&1; echo $?)" 1 "  the same run in an agent's shell: refused"
has "$T/out" "history $LEAK_SHA author: e-mail address — st…" "  the address prints two characters only"
lacks "$T/out" "stand-in@private.example" "  and nowhere in full"
check "$(snap)" "$SNAP" "  a history check changes no ref, in the public repo or the private one"
check "$(git -C "$PUB" for-each-ref | grep -c leak)" 0 "  and pushes nothing"

hist sidebranch
hc sidebranch "$PUBID" "$GHC" "Clean main"
git -C "$T/sidebranch.work" checkout -q -b side; hc sidebranch "Other <stand-in@private.example>" "$GHC" "On a side branch"
hpush sidebranch; histbranch sidebranch
check "$(chk --ref hist-sidebranch)" 1 "a private address on a branch that is not main: refused, every branch is read"
has "$T/out" "author: e-mail address" "  as an author"

hist committer
hc committer "$PUBID" "Someone <stand-in@private.example>" "Rebased by a contributor"
hpush committer; histbranch committer
check "$(chk --ref hist-committer)" 1 "a private committer address: refused"
has "$T/out" "committer: e-mail address" "  as the committer"

hist trailer
hc trailer "$PUBID" "$GHC" $'Credit\n\nCo-Authored-By: Someone <stand-in@private.example>'
hpush trailer; histbranch trailer
check "$(chk --ref hist-trailer)" 1 "a Co-Authored-By line with a private address: refused"
has "$T/out" "message:3: e-mail address" "  in the message, on its line"

hist reviewed
hc reviewed "$PUBID" "$GHC" $'Review\n\nReviewed-by: Someone <stand-in@private.example>'
hpush reviewed; histbranch reviewed
check "$(chk --ref hist-reviewed)" 1 "a Reviewed-by line with a private address: refused, every address in a message is read"
has "$T/out" "message:3: e-mail address" "  in the message"

hist indented
hc indented "$PUBID" "$GHC" $'Squash\n\n    Cc: Someone <stand-in@private.example>'
hpush indented; histbranch indented
check "$(chk --ref hist-indented)" 1 "an indented Cc: line with a private address: refused"

hist subject
hc subject "$PUBID" "$GHC" "Fix the Harbourview script"
hpush subject; histbranch subject
check "$(chk --ref hist-subject)" 1 "a word-list entry in a commit's subject: refused"
has "$T/out" "message:1: private word — Harbourview" "  by the word list, on line 1"

hist control
hc control "$PUBID" "$GHC" $'Subject\x1eReviewed-by: Someone <stand-in@private.example>'
hpush control; histbranch control
check "$(chk --ref hist-control)" 1 "a 0x1e byte in a message cannot shift or hide the fields"
lacks "$T/out" "Traceback" "  no traceback"
has "$T/out" "message:1: e-mail address" "  and the address behind it is found"

hist latin
hc latin "$PUBID" "$GHC" $'Caf\xe9 \xff\xfe\n\nCc: Someone <stand-in@private.example>'
hpush latin; histbranch latin
check "$(chk --ref hist-latin)" 1 "a message that is not UTF-8: read with replacement, not a crash"
lacks "$T/out" "Traceback" "  no traceback"
has "$T/out" "message:3: e-mail address" "  and the address in it is found"

hist refname
hc refname "$PUBID" "$GHC" "Clean"
git -C "$T/refname.work" branch harbourview-fix
hpush refname; histbranch refname
check "$(chk --ref hist-refname)" 1 "a word-list entry in a branch name: refused"
has "$T/out" "history ref refs/heads/harbourview-fix: private word — harbourview" "  as the ref"

hist tagger
hc tagger "$PUBID" "$GHC" "Clean"
GIT_COMMITTER_NAME=Someone GIT_COMMITTER_EMAIL=stand-in@private.example git -C "$T/tagger.work" -c commit.gpgsign=false tag -a v1 -m "release"
hpush tagger; histbranch tagger
TAG_SHA=$(git -C "$T/tagger.work" rev-parse --short=7 v1)
check "$(chk --ref hist-tagger)" 1 "an annotated tag whose tagger has a private address: refused"
has "$T/out" "history $TAG_SHA tagger: e-mail address" "  as the tagger, by the tag object's sha"

# A tag of a tag: the outer tag is clean, the inner one is not. Peeled in one step, only the outer is read.
hist nested
hc nested "$PUBID" "$GHC" "Clean"
GIT_COMMITTER_NAME=Someone GIT_COMMITTER_EMAIL=stand-in@private.example git -C "$T/nested.work" -c commit.gpgsign=false tag -a inner -m "inner"
INNER=$(git -C "$T/nested.work" rev-parse inner)
OUTER=$(printf 'object %s\ntype tag\ntag outer\ntagger Film Maker <maker@example.org> 1700000000 +0000\n\nouter\n' "$INNER" | git -C "$T/nested.work" mktag)
git -C "$T/nested.work" update-ref refs/tags/outer "$OUTER"
git -C "$T/nested.work" tag -d inner > /dev/null
hpush nested; histbranch nested
check "$(chk --ref hist-nested)" 1 "a tag of a tag whose inner tagger has a private address: refused"
has "$T/out" "history ${INNER:0:7} tagger: e-mail address" "  as the inner tag's tagger"

hist word
hc word "Harbourview Bot <bot@users.noreply.github.com>" "$GHC" "A private word in a name"
hpush word; histbranch word
check "$(chk --ref hist-word)" 1 "a private word in a commit's author name: refused"
has "$T/out" "author: private word — Harbourview" "  by the word list"

hist bot
hc bot "dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>" "$GHC" "Bump a dependency"
hpush bot; histbranch bot
check "$(chk --ref hist-bot)" 0 "a bot's noreply address (<id>+<name>[bot]) passes"

hist zone
hc zone "$PUBID" "$PUBID" "Dated in Los Angeles" "2026-10-10T10:00:00 -0700"
hpush zone; histbranch zone
ZONE_SHA=$(git -C "$T/zone.work" rev-parse --short=7 HEAD)
check "$(chk --ref hist-zone)" 0 "a -0700 commit in the public history: passes, with a warning"
has "$T/out" "history $ZONE_SHA author: time zone -0700 (warning)" "  the author's offset"
has "$T/out" "history $ZONE_SHA committer: time zone -0700 (warning)" "  and the committer's"

hist contrib
hc contrib "$PUBID" "$GHC" "Mine"
hc contrib "Guest <guest@contrib.example>" "$GHC" $'A credit\n\nSigned-off-by: Guest <guest@contrib.example>'
hpush contrib
histbranch contrib $'# consented contributors\nmaker@example.org\nGuest <guest@contrib.example>'
check "$(chk --ref hist-contrib)" 0 "a contributor listed in .helloworld/identities: passes"
lacks "$T/out" "WARNING: identities" "  and with the file there, no warning about the machine's config"
HB_REMOTE=contrib histbranch contrib2 'maker@example.org'
check "$(chk --ref hist-contrib2)" 1 "the same history without the contributor in the file: refused"
has "$T/out" "author: e-mail address" "  as the author"
hist clean0; hc clean0 "$PUBID" "$GHC" "Mine"; hpush clean0
HB_REMOTE=clean0 histbranch contrib3 'someone-else@example.org'
check "$(chk --ref hist-contrib3)" 1 "a file that does not list the publishing identity: its own commits refused (the file is the only list)"

hist clean
hc clean "$PUBID" "$GHC" $'Squash\n\nSigned-off-by: '"$PUBID"
hc clean "Octo Cat <12345+octocat@users.noreply.github.com>" "$GHC" "A contributor's PR, merged on GitHub"
git -C "$T/clean.work" -c commit.gpgsign=false tag -a v1 -m "release"
hpush clean; histbranch clean
check "$(chk --ref hist-clean)" 0 "history by the publishing identity, a noreply contributor and GitHub's committer, with a tag: passes"
has "$T/out" "clean:" "  and says clean"

git -C "$R" checkout -q -B hist-gone main; echo "$T/gone.git" > "$R/.helloworld/remote"
git -C "$R" commit -qam "hist gone"; git -C "$R" checkout -q main
check "$(chk --ref hist-gone)" 2 "a public remote that cannot be read: not clean, the history was not scanned (exit 2)"
has "$T/out" "history: not scanned" "  and said"
git -C "$R" checkout -q -B hist-gone2 main; echo "$T/gone.git" > "$R/.helloworld/remote"; echo "p = '/Users/someone/film'" >> "$R/scripts/cut.py"
git -C "$R" commit -qam "hist gone2"; git -C "$R" checkout -q main
check "$(chk --ref hist-gone2)" 1 "an unreadable remote and a finding in the tree: exit 1"

# A replace ref in the private repo would show the gate another tree than the one that goes public.
git -C "$R" checkout -q -B replaced main; echo "p = '/Users/someone/film'" >> "$R/scripts/cut.py"; git -C "$R" commit -qam "leaky"
LEAKY=$(git -C "$R" rev-parse HEAD); git -C "$R" checkout -q main
git -C "$R" replace -f "$(git -C "$R" rev-parse main)" "$LEAKY"
check "$(chk --ref main)" 0 "a replace ref pointing main at a leaky commit: ignored, the real tree is scanned"
git -C "$R" replace -d "$(git -C "$R" rev-parse main)" > /dev/null

echo "publish --pr: a pull request on the public repo, never its main"
# The public URL is a GitHub one, mapped onto the local bare twin by insteadOf (a scratch global
# config), so the slug, the clone's origin and the push all take the real path. gh is a fake on
# PATH that records its arguments and the body it was given. CLAUDECODE is set: PR mode is the
# agent's verb, so private words print masked, as in any agent's shell.
printf '[url "%s"]\n\tinsteadOf = https://github.com/acme/film.git\n' "$PUB" > "$T/gitconfig"
mkdir -p "$T/fakebin"
cat > "$T/fakebin/gh" <<EOF
#!/bin/sh
[ "\$1" = api ] && case "\$2" in repos/*) [ -n "\${FAKE_GH_NOREPO:-}" ] && { echo "gh: HTTP 403" >&2; exit 1; }; printf '%s\n' "\${FAKE_GH_MERGE-false false}"; exit 0;; esac
[ "\$1 \$2 \$3 \$4" = "api -X GET search/issues" ] && { printf '%s\n' "\$@" > "$T/gh.search"; [ -n "\${FAKE_GH_SEARCH_FAIL:-}" ] && { echo '{"message":"Validation Failed"}'; echo "gh: HTTP 422" >&2; exit 1; }; printf '%s' "\${FAKE_GH_PUBLIC_PR-}"; exit 0; }
[ "\$1" = api ] && { [ -n "\${FAKE_GH_NOLOGIN:-}" ] && exit 1; printf '%s\n' "\${FAKE_GH_LOGIN-acme-bot}"; exit 0; }
case "\$*" in *"--state closed"*) printf '%s\n' "\${FAKE_GH_CLOSED-}"; exit 0 ;; esac
[ "\$2" = list ] && [ -n "\${FAKE_GH_LIST_FAIL:-}" ] && { echo "gh: HTTP 502" >&2; exit 1; }
[ "\$2" = list ] && { printf '%s\n' "\${FAKE_GH_LIST-https://github.com/acme/film/pull/7}"; exit 0; }
printf '%s\n' "\$@" > "$T/gh.args"
while [ \$# -gt 0 ]; do [ "\$1" = --body-file ] && cp "\$2" "$T/gh.body"; shift; done
[ -n "\${FAKE_GH_FAIL:-}" ] && { echo "gh: not logged in" >&2; exit 1; }
echo https://github.com/acme/film/pull/7
EOF
chmod +x "$T/fakebin/gh"
prun() { GIT_CONFIG_GLOBAL="$T/gitconfig" PATH="$T/fakebin:$PATH" CLAUDECODE=1 TZ=America/Los_Angeles python3 "$B/helloworld" publish --pr "$R" "$@" < /dev/null > "$T/out" 2>&1; echo $?; }
pubrefs() { git -C "$PUB" for-each-ref --format='%(refname) %(objectname)' | sort; }
gaterefs() { git -C "$R" for-each-ref refs/helloworld | wc -l | tr -d ' '; }
check "$(prun)" 2 "a public remote that is not on GitHub: refused"
has "$T/out" "is not a GitHub URL" "  and said"
git init -q --bare -b main "$T/empty.git"; printf '[url "%s"]\n\tinsteadOf = https://github.com/acme/empty.git\n' "$T/empty.git" >> "$T/gitconfig"
echo https://github.com/acme/empty.git > "$R/.helloworld/remote"; git -C "$R" commit -qam "empty twin"; git -C "$R" push -q origin main
check "$(prun)" 2 "a public repo with no main yet: refused, the first publish is publish"
has "$T/out" "has no main yet" "  and said"
check "$(git -C "$T/empty.git" for-each-ref | wc -l | tr -d ' ')" 0 "  nothing pushed to it"
echo https://github.com/acme/film.git > "$R/.helloworld/remote"; git -C "$R" commit -qam "public URL"; git -C "$R" push -q origin main
CLONE="$R/.git/helloworld/public"
python3 "$B/helloworld" publish "$R" --note x > "$T/out" 2>&1
check "$?" 2 "--note without --pr: a usage error"

check "$(prun)" 0 "nothing new since the last publish: exits clean"
has "$T/out" "nothing to propose — the public main already has exactly this tree" "  and says so"
check "$(pubrefs)" "refs/heads/main $P3" "  nothing pushed: the public repo still has main alone"
check "$([ -e "$T/gh.args" ] && echo opened || echo none)" none "  and no PR opened"

echo "With Zed Quill, a friend." >> "$R/README.md"; git -C "$R" commit -qam "a new line"; git -C "$R" push -q origin main
BR="claude/publish/$(TZ=UTC date +%F)-publish"   # the tool dates its branch in UTC
before=$(pubrefs)
check "$(prun -m 'From MyLaptop')" 1 "a private word in the PR title: refused"
has "$T/out" "PR title:1: private word — My…" "  as the title, masked"
check "$(prun --note 'Recorded at the Harbourview house.')" 1 "a private word in the PR body (--note): refused"
has "$T/out" "PR body:3: private word — Ha…" "  as the body"
check "$(prun --note 'Driven by Zed Quill.')" 1 "a credited name in the PR body: refused, a credit covers the tree only"
has "$T/out" "PR body:3: private word — Ze…" "  as the body"
check "$(prun --note 'Rendered from /Users/someone/film')" 1 "a machine path in the PR body: refused"
has "$T/out" "PR body:3: machine path — /Users/someone" "  as a machine path"
check "$(prun --note 'Rendered on 192.168.1.20.')" 1 "a LAN address in the PR body: refused"
check "$(prun --topic 'Initech cut')" 1 "a private word in the branch name: refused"
has "$T/out" "PR branch:1: private word — in…" "  as the branch"
git -C "$R" config user.name zq-machine
check "$(prun)" 1 "a private word in the commit identity: refused"
has "$T/out" "commit author:1: private word — zq…" "  as the author"
has "$T/out" "commit committer:1: private word — zq…" "  and the committer"
git -C "$R" config user.name "Film Maker"
check "$(FAKE_GH_LOGIN=zq-machine prun)" 1 "a private word in the gh login (the PR's author): refused"
has "$T/out" "PR author (gh login):1: private word — zq…" "  as the PR's author"
has "$T/gh.search" "is:pr is:merged is:public author:zq-machine org:acme" "  after looking for a public merged PR of that login in the target org"
has "$T/gh.search" 'select(.user.login == "zq-machine")' "  whose author is that login"
check "$(FAKE_GH_LOGIN=zq-machine FAKE_GH_SEARCH_FAIL=1 prun)" 1 "a login on the word list whose search fails: scanned, refused"
has "$T/out" "the search for a public merged PR failed, so the login is scanned" "  and said"
has "$T/out" "PR author (gh login):1: private word — zq…" "  as the PR's author (the error body on stdout is not taken for a URL)"
lacks "$T/out" "already public" "  never passed"
check "$(FAKE_GH_LOGIN=zq-machine FAKE_GH_PUBLIC_PR=https://github.com/acme/film/pull/1 prun --topic 'Initech cut')" 1 \
      "a login on the word list that already authored a public merged PR in the org: the author passes"
has "$T/out" "PR author: zq…, already public as the author of https://github.com/acme/film/pull/1" "  and says why, the login masked"
lacks "$T/out" "PR author (gh login)" "  no finding for the author"
has "$T/out" "PR branch:1: private word — in…" "  the run is still refused for the branch (nothing pushed)"
check "$(FAKE_GH_NOLOGIN=1 prun)" 2 "a gh login that cannot be read: refused, never pushed unscanned"
has "$T/out" "cannot read the gh login" "  and said"
check "$(FAKE_GH_MERGE='true false' prun)" 2 "the public repo allows squash merges: refused, GitHub would author that commit"
has "$T/out" "gh api -X PATCH repos/acme/film -F allow_squash_merge=false -F allow_merge_commit=false" "  the PATCH that fixes it is named"
check "$(FAKE_GH_MERGE='false true' prun)" 2 "the public repo allows merge commits: refused"
check "$(FAKE_GH_NOREPO=1 prun)" 2 "merge settings that cannot be read: refused, never pushed unchecked"
has "$T/out" "could not be read" "  and said"
check "$(GIT_AUTHOR_EMAIL=me@studio-mac.local prun)" 1 "an identity whose address names a LAN host (git's auto-detected one): refused"
has "$T/out" "commit author:1: LAN host name — studio-mac.local" "  as a LAN host name"
check "$(GIT_DIR="$R/.git" prun)" 2 "GIT_DIR set: refused, the clone's calls would act on the private repo"
has "$T/out" "GIT_DIR is set" "  and said"
git -C "$R" checkout -q -B badpr main; echo "# Harbourview" >> "$R/scripts/cut.py"; git -C "$R" commit -qam bad
git -C "$R" push -q -f origin badpr:main 2>/dev/null
check "$(prun)" 1 "a hit in a file on origin/main: refused"
has "$T/out" "Nothing was pushed" "  and says nothing was pushed"
git -C "$R" push -q -f origin main:main 2>/dev/null; git -C "$R" checkout -q main
git -C "$R" checkout -q -B automerge main; mkdir -p "$R/.github/workflows"; echo "on: pull_request" > "$R/.github/workflows/auto-merge.yml"
echo .github/workflows/auto-merge.yml >> "$R/.helloworld/allowlist.txt"; git -C "$R" add -A; git -C "$R" commit -qm automerge
git -C "$R" push -q -f origin automerge:main 2>/dev/null
check "$(prun)" 2 "an auto-merge workflow in the tree: refused, auto-merge stays off"
has "$T/out" "this tree has .github/workflows/auto-merge.yml — a PR would merge itself" "  by its name"
GIT_CONFIG_GLOBAL="$T/gitconfig" PATH="$T/fakebin:$PATH" CLAUDECODE=1 python3 "$B/helloworld" publish --pr "$R/scripts" < /dev/null > "$T/out" 2>&1
check "$?" 2 "a subfolder passed as the repo: still refused"
has "$T/out" "auto-merge.yml — a PR would merge itself" "  the workflow is seen from the repo's root"
git -C "$R" checkout -q -B prmerge main; mkdir -p "$R/.github/workflows"; printf 'on: pull_request\njobs: {m: {steps: [{run: gh pr merge --auto --rebase}]}}\n' > "$R/.github/workflows/pr.yml"
echo .github/workflows/pr.yml >> "$R/.helloworld/allowlist.txt"; git -C "$R" add -A; git -C "$R" commit -qm prmerge
git -C "$R" push -q -f origin prmerge:main 2>/dev/null
check "$(prun)" 2 "a workflow of any name that runs gh pr merge --auto: refused"
has "$T/out" "pr.yml — a PR would merge itself" "  by its content"
git -C "$R" checkout -q -B mergify main; printf 'pull_request_rules: []\n' > "$R/.mergify.yml"
echo .mergify.yml >> "$R/.helloworld/allowlist.txt"; git -C "$R" add -A; git -C "$R" commit -qm mergify
git -C "$R" push -q -f origin mergify:main 2>/dev/null
check "$(prun)" 2 "a Mergify config: refused"
has "$T/out" ".mergify.yml — a PR would merge itself" "  and named"
git -C "$R" checkout -q -B accent main; mkdir -p "$R/.github/workflows"; printf 'on: pull_request\njobs: {m: {steps: [{run: gh pr merge --auto}]}}\n' > "$R/.github/workflows/mergé.yml"
printf '.github/workflows/mergé.yml\n' >> "$R/.helloworld/allowlist.txt"; git -C "$R" add -A; git -C "$R" commit -qm accent
git -C "$R" push -q -f origin accent:main 2>/dev/null
check "$(prun)" 2 "a merging workflow whose name is not ASCII: refused (git quotes such a path)"
has "$T/out" "a PR would merge itself" "  and said"
git -C "$R" checkout -q -B kodiak main; printf 'version = 1\n' > "$R/.kodiak.toml"
echo .kodiak.toml >> "$R/.helloworld/allowlist.txt"; git -C "$R" add -A; git -C "$R" commit -qm kodiak
git -C "$R" push -q -f origin kodiak:main 2>/dev/null
check "$(prun)" 2 "a merge bot's config (Kodiak): refused"
git -C "$R" checkout -q -B ghscript main; mkdir -p "$R/.github/workflows"; printf 'on: pull_request\njobs: {m: {steps: [{uses: actions/github-script@v7, with: {script: "github.rest.pulls.merge({})"}}]}}\n' > "$R/.github/workflows/land.yml"
echo .github/workflows/land.yml >> "$R/.helloworld/allowlist.txt"; git -C "$R" add -A; git -C "$R" commit -qm ghscript
git -C "$R" push -q -f origin ghscript:main 2>/dev/null
check "$(prun)" 2 "a workflow that merges through github-script's pulls.merge: refused"
# The bare word on a whole-line comment or in a runs-on expression runs nothing (check.yml's automerge lane held every
# nightly from 2026-11-09 to 2026-12-02); every shape main refused by content still refuses.
cat > "$T/merges.py" <<'PY'
import importlib.machinery as m, importlib.util as u, sys
sp = u.spec_from_loader("helloworld", m.SourceFileLoader("helloworld", sys.argv[1]))
mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
cases = [
    ("# judged on the automerge lane\non: pull_request\n", False),
    ("jobs:\n  c:\n    runs-on: ${{ fromJSON(vars.CI_RUNS_ON_AUTOMERGE || '\"ubuntu-latest\"') }}\n", False),
    ("    run: make check  # the auto-merge lane's carry\n", True),
    ("      run: \"echo build #1 && ./scripts/automerge.sh\"\n", True),
    ("      run: |\n        echo \"step #1\"; ./scripts/automerge.sh\n", True),
    ("    - {name: \"Merge #1\", uses: pascalgn/automerge-action@v0}\n", True),
    ("      run: |\n        echo \"${{ format('PR #{0}', github.event.number) }}\"\n    - uses: pascalgn/automerge-action@v0\n    - run: echo ${{ github.sha }}\n", True),
    ("    if: ${{ contains(github.event.pull_request.labels.*.name, 'automerge') }}\n", True),
    ("    run: ${{ vars.AUTOMERGE_CMD }}\n", True),
    ("    run: echo ${{ oops\n    - uses: pascalgn/automerge-action@v0\n    - run: echo ${{ github.sha }}\n", True),
    ("    run: gh pr merge --auto --rebase\n", True),
    ("    run: gh pr merge --squash\n", True),
    ("    with: {script: \"github.rest.pulls.merge({})\"}\n", True),
    ("    run: curl -X PUT $API/pulls/7/merge\n", True),
    ("    # gh pr merge --auto, kept for later\n", True),
    ("    run: ./scripts/automerge.sh\n", True),
    ("    - uses: pascalgn/automerge-action@v0\n", True),
    ("    run: echo ${{ github.sha }} && ./auto-merge.sh\n", True),
]
print(" ".join("ok" if mod.merges_itself(t) == want else f"FAIL[{t.strip()}]" for t, want in cases))
PY
check "$(python3 "$T/merges.py" "$B/helloworld")" "ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok" "the bare word on a comment line or a runs-on expression passes; every merge shape main refused still refuses"
git -C "$R" push -q -f origin main:main 2>/dev/null; git -C "$R" checkout -q main
check "$(pubrefs)" "$before" "after every refusal, the public repo is unchanged"
check "$([ -e "$T/gh.args" ] && echo opened || echo none)" none "  and no PR was opened"
check "$(gaterefs)" 0 "  and the private repo holds no ref of the gate's own"

refs0=$(pubrefs)
# Hides wharf's guard — in this repo since B5 — by running a copy of the tree without the wharf
# module (guard_path() tries modules/wharf alone since B14b).
NW="$T/nowharf"; mkdir -p "$NW/.claude-plugin" "$NW/modules"; : > "$NW/.claude-plugin/marketplace.json"
cp -R "$B/../../regatta" "$NW/modules/regatta"; cp -R "$B/.." "$NW/modules/helloworld"
check "$(B="$NW/modules/helloworld/bin" prun --note 'One new line in the README.')" 2 "no wharf pre-push guard installed (G30): --pr refused"
has "$T/out" "no pre-push guard: the wharf module's templates/code/git-hooks/pre-push is not installed" "  in one line"
check "$(pubrefs)" "$refs0" "  nothing pushed unguarded"
rm -f "$T/gh.search"
check "$(prun --note 'One new line in the README.')" 0 "a clean tree: pushed as a branch, a PR opened"
check "$([ -e "$T/gh.search" ] && echo searched || echo none)" none "  no search for a login on no word list (the search API's limit is small)"
SHA=$(git -C "$PUB" rev-parse -q --verify "refs/heads/$BR")
check "$(git -C "$PUB" rev-parse main)" "$P3" "  the public main is untouched"
check "$(git -C "$PUB" for-each-ref --format='%(refname)' | sort | tr '\n' ' ')" "refs/heads/$BR refs/heads/main " "  one new ref, the claude/publish branch"
check "$(git -C "$PUB" rev-parse "$SHA^")" "$P3" "  a child of the public main, so the PR is one commit"
check "$(git -C "$PUB" diff --name-only "$P3" "$SHA")" "README.md" "  carrying only what changed"
check "$(git -C "$PUB" log -1 --format=%B "$SHA" | head -1)" "a new line" "  replayed: the private commit's own subject (the replay section below goes further)"
check "$(git -C "$PUB" log -1 --format='%ai|%ci' "$SHA" | grep -c '+0000|.*+0000')" 1 "  both dates in UTC, as publish's: no time zone goes public"
check "$(gaterefs)" 0 "  the ref it fetched by is gone again"
check "$(signoff "$PUB" "$SHA")" "$(git -C "$PUB" log -1 --format='%an <%ae>' "$SHA")" "  exactly one Signed-off-by, equal to the commit's author (the DCO check)"
check "$(git -C "$PUB" log -1 --format=%B "$SHA" | grep -c '^Signed-off-by:')" 1 "  and one line of it"
check "$(git -C "$PUB" log -1 --format=%B "$SHA" | sed -n 2,3p | tr '\n' '|')" "|Signed-off-by: $(git -C "$PUB" log -1 --format='%an <%ae>' "$SHA")|" "  a blank line between the title and the trailer"
has "$T/out" "trailer: Signed-off-by: Film Maker <maker@example.org>" "  the preview shows the trailer before the push"
has "$T/out" "https://github.com/acme/film/pull/7" "  it prints the PR's URL"
check "$(sed -n 1,4p "$T/gh.args" | tr '\n' ' ')" "pr create --repo acme/film " "  gh pr create --repo <the slug>"
has "$T/gh.args" "$BR" "  and the branch as --head"
lacks "$T/gh.args" "--draft" "  not a draft (as public as a PR, and the merge is the gate)"
lacks "$T/gh.args" "--auto" "  and no auto-merge"
has "$T/gh.body" "One new line in the README." "  the note is in the body"
has "$T/gh.body" "0 findings" "  and the scan's verdict"
has "$T/gh.body" "the commit identities and the PR's author; 0 findings" "  the author among what was scanned"
has "$T/gh.body" "README.md ×1" "  the exemptions as file and count"
lacks "$T/gh.body" "dispatch on MyLaptop" "  never their strings"
lacks "$T/gh.body" "$T" "  no local path in the body"
lacks "$T/gh.body" "$(git -C "$R" rev-parse --short=7 main)" "  no private sha in the body, not even a short one"
has "$R/.git/helloworld/PUBLISHED.md" "pr $BR $SHA" "  logged as a PR, not a publish"
check "$([ -x "$CLONE/.git/hooks/pre-push" ] && echo guarded || echo bare)" guarded "  the clone carries the pre-push guard"
GIT_CONFIG_GLOBAL="$T/gitconfig" git -C "$CLONE" push -q origin "refs/heads/$BR:refs/heads/main" > "$T/out" 2>&1
check "$?" 1 "a hand push from the clone onto the public main: refused by its guard"
check "$(git -C "$PUB" rev-parse main)" "$P3" "  the public main is untouched"

mv "$CLONE" "$T/clone.saved"; mkdir -p "$CLONE/.git"
check "$(prun)" 2 "an emptied clone (public/.git no repo): refused, never acts on the private repo"
has "$T/out" "is not a clone of its own" "  and said"
check "$(git -C "$R" remote get-url origin)" "$T/origin.git" "  the private repo's origin is untouched"
rm -rf "$CLONE"; mv "$T/clone.saved" "$CLONE"
rm -f "$T/gh.args"
check "$(prun)" 0 "the same tree again: exits clean"
has "$T/out" "branch $BR already has exactly this tree" "  names the open branch"
check "$([ -e "$T/gh.args" ] && echo opened || echo none)" none "  no second PR"
check "$(FAKE_GH_LIST_FAIL=1 prun)" 2 "the same tree, GitHub not saying whether its PR is open: not silently clean"
has "$T/out" "could not be checked for a PR (gh: HTTP 502): run this again" "  and said"
check "$([ -e "$T/gh.args" ] && echo opened || echo none)" none "  no PR opened on an unread answer"
refs1=$(pubrefs)
check "$(FAKE_GH_LIST= prun --note 'One new line in the README.')" 0 "the same tree, its branch with no open PR: the PR opened"
check "$(pubrefs)" "$refs1" "  nothing pushed: the branch as it was"
check "$(grep -Fxc -e create -e "$BR" "$T/gh.args")" 2 "  on that branch"
has "$T/gh.body" "One new line in the README." "  with a body of its own"
has "$T/out" "Proposed $(git -C "$PUB" rev-parse --short=7 "$BR") as $BR" "  and the branch's own commit named"
rm -f "$T/gh.args"
check "$(FAKE_GH_LIST= FAKE_GH_FAIL=1 prun)" 2 "  gh fails there: exit 2"
has "$T/out" "On GitHub already: $BR" "  saying the branch is up, and no push"
rm -f "$T/gh.args"
# a branch whose commits say something else than this run would write (a subject reworded since) is no road for this PR
MSGOLD=$(git -C "$PUB" rev-parse "refs/heads/$BR"); AW=$(git -C "$PUB" log -1 --format=%an "$MSGOLD"); EW=$(git -C "$PUB" log -1 --format=%ae "$MSGOLD")
MSGNEW=$(GIT_AUTHOR_NAME="$AW" GIT_AUTHOR_EMAIL="$EW" GIT_COMMITTER_NAME="$AW" GIT_COMMITTER_EMAIL="$EW" git -C "$PUB" commit-tree "$MSGOLD^{tree}" -p "$P3" \
  -m "An older subject" -m "Signed-off-by: $AW <$EW>")
git -C "$PUB" update-ref "refs/heads/$BR" "$MSGNEW"
check "$(FAKE_GH_LIST= prun)" 0 "the branch's commits say other words than this run: proposed as a new branch"
check "$(grep -Fxc "$BR-2" "$T/gh.args")" 1 "  the PR is that one's"
check "$(git -C "$PUB" log -1 --format=%s "$BR-2")" "a new line" "  whose commit says what the PR lists"
rm -f "$T/gh.args"; git -C "$PUB" update-ref -d "refs/heads/$BR-2"
git -C "$PUB" update-ref "refs/heads/$BR" "$MSGOLD"
# A proposal the gate pushed before it signed: same tree, same parent, no trailer. It fails the
# public DCO check for good, so a run must push a signed one beside it, not point at it.
SIGNED=$(git -C "$PUB" rev-parse "refs/heads/$BR")
AN=$(git -C "$PUB" log -1 --format=%an "$SIGNED"); AE=$(git -C "$PUB" log -1 --format=%ae "$SIGNED")
U=$(GIT_AUTHOR_NAME="$AN" GIT_AUTHOR_EMAIL="$AE" GIT_COMMITTER_NAME="$AN" GIT_COMMITTER_EMAIL="$AE" \
    GIT_AUTHOR_DATE="1700000000 +0000" GIT_COMMITTER_DATE="1700000000 +0000" GIT_CONFIG_GLOBAL="$T/gitconfig" git -C "$PUB" commit-tree "$(git -C "$PUB" rev-parse "$BR^{tree}")" -p "$P3" -m "Unsigned")
git -C "$PUB" update-ref "refs/heads/$BR" "$U"
rm -f "$T/gh.args"
check "$(prun)" 0 "the same tree, unsigned: proposed again"
check "$(git -C "$PUB" rev-parse -q --verify "refs/heads/$BR-2" > /dev/null && echo pushed || echo none)" pushed "  as a new branch beside the unsigned one"
check "$(git -C "$PUB" log -1 --format=%B "$BR-2" | grep -c '^Signed-off-by:')" 1 "  and signed"
has "$T/gh.args" "$BR-2" "  with its own PR"
git -C "$PUB" update-ref "refs/heads/$BR" "$SIGNED"; git -C "$PUB" update-ref -d "refs/heads/$BR-2"
git -C "$CLONE" update-ref -d "refs/heads/$BR-2"; git -C "$CLONE" update-ref -d "refs/remotes/origin/$BR-2"

echo "A later line." >> "$R/README.md"; git -C "$R" commit -qam "another"; git -C "$R" push -q origin main
check "$(FAKE_GH_FAIL=1 prun)" 2 "gh fails: exit 2"
has "$T/out" "but no PR" "  says the branch went up without a PR"
has "$T/out" "Pushed $BR-2" "  a second branch the same day gets -2"
has "$T/out" "run this again: it opens the PR and pushes nothing" "  and the way on"
check "$(git -C "$PUB" rev-parse main)" "$P3" "  the public main is still untouched"

grep -vxF config/render.yaml "$R/.helloworld/allowlist.txt" > "$T/al" && cp "$T/al" "$R/.helloworld/allowlist.txt"
git -C "$R" commit -qam "drop a file"; git -C "$R" push -q origin main
check "$(FAKE_GH_LOGIN=zq-machine FAKE_GH_PUBLIC_PR=https://github.com/acme/film/pull/1 prun)" 0 \
      "a tree that removes a public file, opened by a login already public in the org: a PR"
has "$T/gh.body" "(the PR's author is already public in this org); 0 findings" "  the body says the author was not scanned"
has "$T/gh.body" "Removes 1 file from main, not named here." "  the body counts the removed file"
lacks "$T/gh.body" "render.yaml" "  without naming it (a take-back must not be refused for its own subject)"
# A file merged on GitHub whose name holds a private word and a space; the take-back keeps its
# content under a clean name. The body names neither the old path nor a rename of it, counts the
# spaced path once, and an agent's output masks the word.
git -C "$T/gh" pull -q origin main; mkdir -p "$T/gh/docs"; echo "same words" > "$T/gh/docs/Harbourview notes.md"
git -C "$T/gh" add -A; git -C "$T/gh" commit -qm "A note"; git -C "$T/gh" push -q origin main
echo "same words" > "$R/docs/notes.md"; echo docs/notes.md >> "$R/.helloworld/allowlist.txt"
git -C "$R" add -A; git -C "$R" commit -qm "take back"; git -C "$R" push -q origin main
check "$(prun)" 0 "a take-back that renames a leaked file: a PR, not refused for naming it"
has "$T/gh.body" "Removes 2 files from main, not named here." "  a removed path with a space counts once"
lacks "$T/gh.body" "Harbourview" "  the body never names the old path, not even as a rename"
lacks "$T/out" "Harbourview" "  and the agent's output masks it in the diff-stat"

# A commit GitHub authored on the public main with a private address: PR mode refuses before any
# push, and publish does too. (The scratch public main is then put back, as the owner's hard push would.)
GOOD=$(git -C "$PUB" rev-parse main); git -C "$T/gh" pull -q origin main
GIT_AUTHOR_NAME=Someone GIT_AUTHOR_EMAIL=stand-in@private.example git -C "$T/gh" commit -q --allow-empty -m "Squash"
git -C "$T/gh" push -q origin main; before=$(pubrefs)
check "$(prun)" 1 "publish --pr: a private address in the public main's history: refused"
has "$T/out" "author: e-mail address" "  as an author"
has "$T/out" "Nothing was pushed" "  and says nothing was pushed"
check "$(pubrefs)" "$before" "  the public repo is unchanged"
check "$(GIT_CONFIG_GLOBAL="$T/gitconfig" pub "$NAME")" 1 "publish: the same history: refused before asking for the name"
has "$T/out" "author: e-mail address — stand-in@private.example" "  with the history finding in its output"
lacks "$T/out" "Type the public repo" "  before asking for the name"
git -C "$PUB" update-ref refs/heads/main "$GOOD"; git -C "$T/gh" reset -q --hard "$GOOD"

# .helloworld/identities at origin/main that lacks the address git would commit as: publish and
# publish --pr refuse (exit 2) and say where to add it, without printing the address.
git -C "$R" checkout -q -B noident main; printf 'someone-else@example.org\n' > "$R/.helloworld/identities"
git -C "$R" add -A; git -C "$R" commit -qm "identities"; git -C "$R" push -q -f origin noident:main 2>/dev/null
check "$(prun)" 2 "publish --pr: an identities file without the committing address: refused"
has "$T/out" "is not in .helloworld/identities" "  and said where to add it"
lacks "$T/out" "maker@example.org" "  without printing the address"
check "$(GIT_CONFIG_GLOBAL="$T/gitconfig" pub "$NAME")" 2 "publish: the same file: refused before asking for the name"
# A GitHub noreply committing address passes without a line, as the history scan and the files'
# headers promise; the private word in the title stops the run at the scan (1), so nothing is pushed.
git -C "$R" config user.email 9+maker@users.noreply.github.com; before=$(pubrefs)
check "$(prun -m 'From MyLaptop')" 1 "publish --pr: a noreply committing address, not listed: past the identities check"
lacks "$T/out" "is not in .helloworld/identities" "  without the identities refusal"
has "$T/out" "PR title:1: private word" "  stopped by the title, as planned"
lacks "$T/out" "e-mail address — 9+" "  and the noreply address is no finding (a guard on the identity scan's skips)"
check "$(pubrefs)" "$before" "  the public repo is unchanged"
git -C "$R" config user.email '9+maker[bot]@users.noreply.github.com'
check "$(prun)" 2 "publish --pr: a bot's noreply address, not listed: refused, the gate's commit is a person's"
has "$T/out" "is not in .helloworld/identities" "  with the identities refusal"
git -C "$R" config user.email noreply@github.com
check "$(prun)" 2 "publish --pr: GitHub's committer address as git's own: refused"
git -C "$R" config user.email maker@example.org
git -C "$R" push -q -f origin main:main 2>/dev/null; git -C "$R" checkout -q main

# A workflow merged on GitHub that merges PRs: the public main itself would merge the next one.
git -C "$T/gh" pull -q origin main; mkdir -p "$T/gh/.github/workflows"
printf 'on: pull_request_target\njobs: {m: {steps: [{run: gh pr merge --squash}]}}\n' > "$T/gh/.github/workflows/land.yml"
git -C "$T/gh" add -A; git -C "$T/gh" commit -qm "A workflow"; git -C "$T/gh" push -q origin main
echo "One more." >> "$R/README.md"; git -C "$R" commit -qam "one more"; git -C "$R" push -q origin main
check "$(prun)" 2 "a workflow on the public main that merges PRs: refused"
has "$T/out" "the public main has .github/workflows/land.yml — a PR would merge itself" "  and named"
check "$(gaterefs)" 0 "after every PR run, no ref of the gate's own in the private repo"

echo "the replay: the curated commits since the public main's tree, one by one (D1-B)"
# A second scratch pair: a private repo published once, then six commits of every kind. The
# agent trailers are assembled at run time, so this file carries no address or session link.
R2="$T/rp"; PUB2="$T/rp-public.git"
git init -q --bare -b main "$T/rp-origin.git"; git init -q --bare -b main "$PUB2"
git init -q -b main "$R2"; git -C "$R2" config user.name "Film Maker"; git -C "$R2" config user.email maker@example.org
git -C "$R2" config commit.gpgsign false; git -C "$R2" remote add origin "$T/rp-origin.git"
printf '[url "%s"]\n\tinsteadOf = https://github.com/acme/tool.git\n' "$PUB2" >> "$T/gitconfig"
mkdir -p "$R2/.helloworld"; printf '# Tool\n' > "$R2/README.md"; printf 'print(1)\n' > "$R2/tool.py"; printf 'a\n' > "$R2/notes.md"
printf 'README.md\ntool.py\n' > "$R2/.helloworld/allowlist.txt"; echo https://github.com/acme/tool.git > "$R2/.helloworld/remote"
# rc <subject> [body]: commit everything; up: send main to the scratch origin.
rc() { git -C "$R2" add -A; git -C "$R2" commit -q -m "$1" ${2:+-m "$2"}; }
up() { git -C "$R2" push -q origin main; }
rc "Docs: the first README"; up
python3 "$T/answer.py" acme/tool env -u CLAUDECODE GIT_CONFIG_GLOBAL="$T/gitconfig" python3 "$B/helloworld" publish "$R2" > "$T/out" 2>&1
check "$?" 0 "the first publish of a second twin (one commit, as ever)"
P0=$(git -C "$PUB2" rev-parse main)
CA1="Co-Authored-By: Claude Opus 5.5 <noreply@""anthropic.com>"
CA2="Co-authored-by: Claude Opus 4.6 (1M context) <noreply@""anthropic.com>"
CS="Claude-""Session: https://claude.ai/code/""sess""ion_01ABCDEFGHIJKLMN"
printf 'print(2)\n' > "$R2/tool.py"; rc "Tool: prints two" "Why: one was not enough.

$CA1
$CA2
$CS
Signed-off-by: Film Maker <maker@example.org>"
C1=$(git -C "$R2" rev-parse HEAD)
printf '# Tool, half\n' > "$R2/README.md"; rc "wip: changes between turns"
printf 'print(2)  # Harbourview\n' > "$R2/tool.py"; rc "Tool: a leak"
printf 'print(3)\n' > "$R2/tool.py"; rc "Tool: the leak taken back"
printf 'b\n' >> "$R2/notes.md"; rc "Project: notes"
printf '# Tool\nRun it.\n' > "$R2/README.md"; rc "Docs: the README says how to run it" "Written at the Harbourview house."
C6=$(git -C "$R2" rev-parse HEAD)
up
chk2() { GIT_CONFIG_GLOBAL="$T/gitconfig" env -u CLAUDECODE python3 "$B/helloworld" check "$R2" "$@" > "$T/out" 2>&1; echo $?; }
prun2() { GIT_CONFIG_GLOBAL="$T/gitconfig" PATH="$T/fakebin:$PATH" CLAUDECODE=1 TZ=America/Los_Angeles python3 "$B/helloworld" publish --pr "$R2" "$@" < /dev/null > "$T/out" 2>&1; echo $?; }
pub2refs() { git -C "$PUB2" for-each-ref --format='%(refname) %(objectname)' | sort; }
check "$(chk2)" 0 "check: the dry replay, nothing pushed"
has "$T/out" "replay: base $(git -C "$R2" rev-parse --short=7 main~6)" "  the base found by tree: the commit the first publish was made from"
has "$T/out" "3 commit(s) would go up, 2 folded, 1 private only" "  three commits, two folds, one private"
has "$T/out" "$(git -C "$R2" rev-parse --short=7 main~4)   fold: a checkpoint" "  a wip: commit folds"
has "$T/out" "$(git -C "$R2" rev-parse --short=7 main~3)   fold: its tree has 1 finding(s)" "  a leak planted in a middle commit folds"
has "$T/out" "→ Tool: the leak taken back [carries 2 folded]" "  into the next commit that passes"
has "$T/out" "private: no published file changed" "  a commit that changes no published file stays private"
has "$T/out" "→ Docs: the README says how to run it [its body has findings: the subject goes alone]" "  a body that fails: the subject alone"
has "$T/out" "pending: 5 commit(s) not yet public (3 would go up, 2 fold into them)" "  pending (G3): the commits that go up and those folded into them, not the private one"
lacks "$T/out" "publish soon" "  five is G3's ceiling, not over it"
check "$(pub2refs)" "refs/heads/main $P0" "  check pushed nothing"
check "$(prun2 --squash)" 0 "--squash: one commit, as before the replay"
BR2="claude/publish/$(TZ=UTC date +%F)-publish"
check "$(git -C "$PUB2" rev-list --count "$P0..$BR2")" 1 "  one commit on the public main"
has "$T/gh.body" "as one commit on main (squashed: on request)" "  the body says why"
lacks "$T/gh.body" "Commits, oldest first" "  and lists no replayed subjects"
has "$R2/.git/helloworld/PUBLISHED.md" "    squash (on request): $C6 → $(git -C "$PUB2" rev-parse "$BR2")" "  the private report maps the squash"
git -C "$PUB2" update-ref -d "refs/heads/$BR2"
check "$(prun2)" 0 "publish --pr: the replay"
TIP=$(git -C "$PUB2" rev-parse "$BR2")
check "$(git -C "$PUB2" log --reverse --format=%s "$P0..$TIP" | tr '\n' '|')" \
      "Tool: prints two|Tool: the leak taken back|Docs: the README says how to run it|" "  three public commits, the curated subjects, in order"
leaked=0; for c in $(git -C "$PUB2" rev-list "$P0..$TIP"); do git -C "$PUB2" grep -q Harbourview "$c" && leaked=1; done
check "$leaked" 0 "  the planted leak is in no public tree"
check "$(git -C "$PUB2" log -1 --format=%B "$TIP~2" | sed '/^$/d' | tr '\n' '|')" \
      "Tool: prints two|Why: one was not enough.|Signed-off-by: Film Maker <maker@example.org>|" "  the body kept, every trailer dropped but the gate's Signed-off-by"
check "$(git -C "$PUB2" log --format=%B "$P0..$TIP" | grep -ciE 'co-authored-by|claude-session|anthropic')" 0 "  both Co-Authored-By spellings and the session link: gone"
check "$(git -C "$PUB2" log -1 --format=%B "$TIP" | sed '/^$/d' | tr '\n' '|')" \
      "Docs: the README says how to run it|Signed-off-by: Film Maker <maker@example.org>|" "  the failing body dropped, the subject alone"
check "$(git -C "$PUB2" log -1 --format='%at %ct' "$TIP~2")" "$(git -C "$R2" log -1 --format='%at %ct' "$C1")" "  each commit keeps its private dates"
check "$(git -C "$PUB2" log --format='%ai|%ci' "$P0..$TIP" | grep -c '+0000|.*+0000')" 3 "  in UTC"
check "$(git -C "$PUB2" log --format='%an <%ae>' "$P0..$TIP" | sort -u)" "Film Maker <maker@example.org>" "  under the publishing identity"
check "$(git -C "$PUB2" ls-tree -r "$TIP")" "$(git -C "$R2" ls-tree -r "$C6" README.md tool.py)" "  ending on origin/main's published files"
has "$T/gh.body" "as 3 commits replayed from the private history one by one, each scanned on its own, 2 folded into the commit after them, 1 with the subject alone" "  the body counts them"
lacks "$T/gh.body" "Harbourview" "  and names no fold's reason"
lacks "$T/gh.body" "$(git -C "$R2" rev-parse --short=7 "$C1")" "  nor a private sha"
# S3, the log (the design's D2-A): the subjects and the counts in the PR body, the rest private.
has "$T/gh.body" "Commits, oldest first: 3 replayed, 2 folded, 1 refused (1 body dropped, the subject alone)." "  the body counts replayed, folded and refused"
check "$(awk '/^```/{n++; next} n==1' "$T/gh.body" | tr '\n' '|')" \
      "Tool: prints two|Tool: the leak taken back|Docs: the README says how to run it|" "  and lists each replayed subject, oldest first, fenced"
lacks "$T/gh.body" "tool.py:1" "  no finding's file:line"
lacks "$T/gh.body" "a checkpoint" "  no fold's reason"
LOG2="$R2/.git/helloworld/PUBLISHED.md"
has "$LOG2" "- $(TZ=UTC date +%F) pr $BR2 $TIP https://github.com/acme/film/pull/7" "the private report: under the PR's row in the git dir's PUBLISHED.md"
has "$LOG2" "    replay onto $P0 from base $(git -C "$R2" rev-parse main~6): 3 replayed, 2 folded, 1 private only, 1 refused" "  the base, the public main and the counts"
has "$LOG2" "    $C1 → $(git -C "$PUB2" rev-parse "$TIP~2"), tree" "  the sha map: private to public, full shas"
has "$LOG2" "    $(git -C "$R2" rev-parse main~4) → folded into $(git -C "$PUB2" rev-parse "$TIP~1"): a checkpoint" "  each fold, what carries it and why"
has "$LOG2" "    $(git -C "$R2" rev-parse main~3) → folded into $(git -C "$PUB2" rev-parse "$TIP~1"): its tree has 1 finding(s)" "  the planted leak's fold"
has "$LOG2" "        tool.py:1: private word — Ha…" "  its finding at file:line, masked as an agent's shell prints it"
has "$LOG2" "    $(git -C "$R2" rev-parse main~1) → private: no published file changed" "  the commit that stayed private"
has "$LOG2" "    $C6 → $TIP, tree" "  the last commit mapped"
has "$LOG2" "        body:1: private word — Ha…" "  the dropped body's finding, its line"
has "$LOG2" "    the public shas are the proposal's: a rebase merge on GitHub rewrites them, the trees stay" "  and what the map is worth after the merge"
check "$(grep -cvE '^(- |# |    )' "$LOG2")" 0 "  every report line indented: publish reads the rows alone"
check "$(chk2)" 0 "  a report in the log moves nothing check reads"
has "$T/out" "pending: 5 commit(s)" "  the same pending: a proposal is not a publish until its merge"
git -C "$PUB2" update-ref -d "refs/heads/$BR2"
check "$(prun2)" 0 "the same span again, its branch gone"
check "$(git -C "$PUB2" rev-parse "$BR2")" "$TIP" "  the same shas: the dates are the private ones"
check "$(prun2)" 0 "  and with the branch there, nothing proposed twice"
has "$T/out" "branch $BR2 already has exactly this tree" "  (a replay of three counts as on top of the public main)"

printf 'print(4)\n' > "$R2/tool.py"; rc "Tool: tuned on MyLaptop"; C7=$(git -C "$R2" rev-parse HEAD); up
before=$(pub2refs)
check "$(chk2)" 0 "check: a subject the scan refuses is printed, not counted (a work branch's checkpoints)"
has "$T/out" "replay REFUSED: ${C7:0:7}'s subject has a private word — MyLaptop" "  as the replay's refusal"
has "$T/out" ".helloworld/messages: ${C7:0:12} <a public subject>" "  naming the fix"
check "$(prun2)" 1 "publish --pr: a private word in a replayed subject: refused"
has "$T/out" "replay ${C7:0:12} subject: private word — My…" "  as that commit's subject, masked"
has "$T/out" "in .helloworld/messages" "  with the override line to add"
check "$(pub2refs)" "$before" "  nothing pushed"
printf '# reviewed\n%s Tool: tuned\n' "${C7:0:12}" > "$R2/.helloworld/messages"; rc "Project: a public subject for the tuning commit"; up
check "$(prun2)" 0 "with its line in .helloworld/messages: the run goes on"
check "$(git -C "$PUB2" log -1 --format=%s "$BR2-2")" "Tool: tuned" "  the commit goes up under the reviewed subject"
has "$T/gh.body" "4 replayed, 2 folded, 2 refused (1 body dropped, the subject alone; 1 subject replaced by a reviewed line)." "  the body counts the reviewed subject among the refused"
has "$T/gh.body" "Tool: tuned" "  and lists it"
lacks "$T/gh.body" "on MyLaptop" "  never the subject it replaced"
has "$R2/.git/helloworld/PUBLISHED.md" "        the reviewed subject from .helloworld/messages; it was: Tool: tuned on My…" "  the private report keeps what it replaced, masked"
check "$(git -C "$PUB2" rev-list --count "$P0..$BR2-2")" 4 "  after the three before it"
printf '%s nope\n' "zz" > "$R2/.helloworld/messages"; rc "Project: a bad line"; up
check "$(chk2)" 2 "a messages line that is not <sha> <subject>: refused"
has "$T/out" "is not <private sha> <public subject>" "  and said"
git -C "$R2" revert --no-edit HEAD > /dev/null; up
# The reviewed ref's lists bound every public tree: a file and a credit it took back fold, and a
# replayed message meets the whole word list, a credit or not (the /finish review, 2026-10-20).
BEFORE=$(git -C "$R2" rev-parse HEAD)
printf 'README.md\ntool.py\nnotes.md\nCREDITS.yaml\n' > "$R2/.helloworld/allowlist.txt"; printf 'people:\n  - {name: "Zed Quill"}\n' > "$R2/CREDITS.yaml"
rc "Project: the notes and a credit go public"; CX=$(git -C "$R2" rev-parse HEAD)
printf 'README.md\ntool.py\n' > "$R2/.helloworld/allowlist.txt"; rm "$R2/CREDITS.yaml"; printf 'print(5)\n' > "$R2/tool.py"; rc "Tool: five"; up
check "$(chk2)" 0 "a file and a credit allowlisted, then taken back: check passes"
has "$T/out" "${CX:0:7}   fold: its lists hold 3 entr(ies) origin/main took back" "  the commit that listed them folds"
check "$(prun2)" 0 "  publish --pr: the replay goes up"
leaked=0; for c in $(git -C "$PUB2" rev-list --all); do git -C "$PUB2" cat-file -e "$c:notes.md" 2>/dev/null && leaked=1; done
check "$leaked" 0 "  the taken-back file is in no public tree"
printf 'README.md\ntool.py\nCREDITS.yaml\n' > "$R2/.helloworld/allowlist.txt"; printf 'people:\n  - {name: "Zed Quill"}\n' > "$R2/CREDITS.yaml"; rc "Project: the credits go public"
printf 'print(6)\n' > "$R2/tool.py"; rc "Tool: six, reviewed by Zed Quill"; CQ=$(git -C "$R2" rev-parse HEAD); up
check "$(chk2)" 0 "a credited name in a replayed subject: printed, not counted"
has "$T/out" "replay REFUSED: ${CQ:0:7}'s subject has a private word" "  refused all the same: a credit is consent for the tree, not the message"
git -C "$R2" diff --binary HEAD "$BEFORE" | git -C "$R2" apply; rc "Project: back as it was"; up

# A message's own patterns (D2 of the S2 digest, the owner's A, 2026-10-20): a sha, a cross-repo
# ref, a session id. Made up, the session id assembled at run time like the trailers above.
P_SHA="1a2b3c4d"; P_REF="acme/tool#12"; P_REPO="tool#3"; P_URL="github.com/acme/tool/pull/12"
P_UUID="12345678-90ab-cdef-1234-567890abcdef"; P_SID="sess""ion_9XYZ12345"
printf '%s Tool: six\n' "${CQ:0:12}" >> "$R2/.helloworld/messages"; rc "Project: a public subject for the credited commit"
n=7; BODIES=""
for v in "$P_SHA" "$P_REF" "$P_REPO" "$P_URL" "$P_UUID" "$P_SID"; do
  printf 'print(%s)\n' "$n" > "$R2/tool.py"; rc "Tool: $n" "Why: as $v said."; BODIES="$BODIES|Tool: $n"; n=$((n+1))
done
up
check "$(chk2)" 0 "a body with a sha, a cross-repo ref or a session id: check passes"
has "$T/out" "fold into them) — more than 5 (G3): publish soon" "  pending over G3's ceiling (no PR merged yet): said, not counted"
for k in 7 8 9 10 11 12; do
  has "$T/out" "→ Tool: $k [its body has findings: the subject goes alone]" "  Tool: $k's body is dropped"
done
lacks "$T/out" "replay REFUSED" "  and no subject is refused"
check "$(prun2 -m "Publish after $P_SHA")" 1 "publish --pr: a sha in the PR title (a squash's or a tail's message): refused"
has "$T/out" "PR title: commit sha — $P_SHA" "  and named"
check "$(prun2 -m "Publish for $P_REF")" 1 "publish --pr: a cross-repo ref in the PR title: refused"
check "$(prun2)" 0 "publish --pr: the replay goes up without those bodies"
# The branch this publish named ("Proposed <sha> as <branch>"), not the newest by creatordate: a
# replayed tip carries its private commit's date, a squash the second it ran, so two publish branches
# can tie there, and the earlier one came back (the twin's CI, 2026-10-23). --verify: a bare
# rev-parse echoes a name it cannot resolve, and an empty range would pass the next case unread.
proposed() { sed -n 's/^Proposed [0-9a-f]* as \(claude\/publish\/[^ ]*\) .*/\1/p' "$T/out" | tail -1; }
check "$(proposed | grep -c '^claude/publish/.')" 1 "  the run named its branch"
TIPD=$(git -C "$PUB2" rev-parse --verify -q "refs/heads/$(proposed)")
check "$(git -C "$PUB2" log --format=%B "$P0..$TIPD" | grep -cE "$P_SHA|tool#|acme/tool/pull|$P_UUID|$P_SID")" 0 "  no public commit carries any of them"
check "$(git -C "$PUB2" log -1 --format=%B "$TIPD" | sed '/^$/d' | tr '\n' '|')" \
      "Tool: 12|Signed-off-by: Film Maker <maker@example.org>|" "  the subject alone, then the gate's trailer"
BEFORE=$(git -C "$R2" rev-parse HEAD)
for v in "$P_SHA" "$P_REF" "$P_REPO" "$P_URL" "$P_UUID" "$P_SID"; do
  printf 'print(%s)\n' "$n" > "$R2/tool.py"; rc "Tool: after $v"; n=$((n+1))
done
SUBJ=$(git -C "$R2" rev-list --reverse "$BEFORE..HEAD" | tr '\n' ' '); up
check "$(chk2)" 0 "a subject with a sha, a cross-repo ref or a session id: printed, not counted"
set -- $SUBJ
has "$T/out" "replay REFUSED: ${1:0:7}'s subject has a commit sha — $P_SHA" "  a sha refuses its subject, the commit named"
has "$T/out" "replay REFUSED: ${2:0:7}'s subject has a cross-repo ref — $P_REF" "  owner/repo#N refuses"
has "$T/out" "replay REFUSED: ${3:0:7}'s subject has a cross-repo ref — $P_REPO" "  repo#N refuses"
has "$T/out" "replay REFUSED: ${4:0:7}'s subject has a cross-repo ref — $P_URL" "  a link to a pull refuses"
has "$T/out" "replay REFUSED: ${5:0:7}'s subject has a session id — $P_UUID" "  a uuid refuses"
has "$T/out" "replay REFUSED: ${6:0:7}'s subject has a session id — $P_SID" "  session_<id> refuses"
lacks "$T/out" "replay REFUSED: ${5:0:7}'s subject has a commit sha" "  a uuid's hex blocks are not a sha too"
before=$(pub2refs)
check "$(prun2)" 1 "  publish --pr refuses them"
check "$(pub2refs)" "$before" "  nothing pushed"
set --
git -C "$R2" diff --binary HEAD "$BEFORE" | git -C "$R2" apply; rc "Project: back as it was, again"; up

# An open replay branch vouches only for trees this run scans (review 2026-10-20): a word added
# to the list since must not ride in on an earlier commit's tree when that branch is merged.
for c in $SUBJ; do printf '%s Tool: after a reference\n' "${c:0:12}" >> "$R2/.helloworld/messages"; done
rc "Project: public subjects for the six refused above"
BEFORE=$(git -C "$R2" rev-parse HEAD)
printf 'print(50)  # Gizmoworks\n' > "$R2/tool.py"; rc "Tool: fifty"
printf 'print(51)\n' > "$R2/tool.py"; rc "Tool: fifty-one"; up
check "$(prun2 --topic vouch)" 0 "two commits go up as a replay branch"
check "$(prun2 --topic vouch)" 0 "  run again: that open branch is enough"
has "$T/out" "nothing to propose — branch" "  and named"
cp "$HELLOWORLD_WORDLIST" "$T/words.bak"; echo Gizmoworks >> "$HELLOWORLD_WORDLIST"
before=$(pub2refs)
check "$(prun2 --topic vouch)" 0 "the first commit's word now listed: the open branch is not enough"
lacks "$T/out" "nothing to propose" "  it pushes the replay as it stands"
check "$([ "$(pub2refs)" != "$before" ] && echo pushed)" pushed "  a new branch went up"
mv "$T/words.bak" "$HELLOWORLD_WORDLIST"
git -C "$R2" diff --binary HEAD "$BEFORE" | git -C "$R2" apply; rc "Project: back as it was, a third time"; up

# Every replayed tree is judged with the ref's exemptions, not its own (2026-10-21): a string that
# went public with the ref anyway stops folding the commits made before it was exempted. Only the
# exact string, only in the file the ref names; anything else folds as before.
BEFORE=$(git -C "$R2" rev-parse HEAD)
printf 'print(58)  # Harbourview Lane\n' > "$R2/tool.py"; echo "tool.py:Harbourview Lane" >> "$R2/.helloworld/exemptions.txt"
rc "Tool: the lane"; CE0=$(git -C "$R2" rev-parse HEAD)
printf 'print(59)\n' > "$R2/tool.py"
git -C "$R2" show "$BEFORE:.helloworld/exemptions.txt" > "$R2/.helloworld/exemptions.txt" 2>/dev/null || rm -f "$R2/.helloworld/exemptions.txt"
rc "Tool: fifty-nine"; CEB=$(git -C "$R2" rev-parse HEAD)
printf 'print(60)  # Harbourview Road\n' > "$R2/tool.py"; rc "Tool: sixty"; CE1=$(git -C "$R2" rev-parse HEAD)
printf '# Tool\nRun it. Harbourview Road\n' > "$R2/README.md"; rc "Docs: the road in the README"; CE2=$(git -C "$R2" rev-parse HEAD)
printf '# Tool\nRun it twice.\n' > "$R2/README.md"; rc "Docs: run it twice"; CE3=$(git -C "$R2" rev-parse HEAD)
printf 'print(61)  # Harbourview Road, Harbourview Hill\n' > "$R2/tool.py"; rc "Tool: sixty-one"; CE4=$(git -C "$R2" rev-parse HEAD)
printf 'print(62)  # Harbourview Road\n' > "$R2/tool.py"; rc "Tool: sixty-two"; CE5=$(git -C "$R2" rev-parse HEAD)
echo "tool.py:Harbourview Road" >> "$R2/.helloworld/exemptions.txt"; rc "Project: the road is public"; CE6=$(git -C "$R2" rev-parse HEAD); up
check "$(chk2)" 0 "a string exempted at the ref, in commits made before the exemption: check passes"
has "$T/out" 'exemption used: tool.py: "Harbourview Road" cleared 1' "  the ref's own scan uses the exemption"
has "$T/out" "${CE1:0:7} → Tool: sixty" "  the first commit to hold the string goes up on its own, cleared by the ref's exemption"
lacks "$T/out" "${CE1:0:7}   fold" "  and does not fold into the exemption's commit"
lacks "$T/out" "${CE1:0:7} → Tool: sixty [carries" "  and carries nothing: the ref's exemption complaints are not an older tree's findings"
has "$T/out" "${CE0:0:7}   fold: its tree has 1 finding(s)" "  an exemption a commit had and the ref took back clears nothing: it folds"
has "$T/out" "${CEB:0:7} → Tool: fifty-nine [carries 1 folded]" "  carried by the next that passes"
has "$T/out" "${CE2:0:7}   fold: its tree has 1 finding(s)" "  the same string in another file: the ref's exemption for tool.py does not clear README.md"
has "$T/out" "${CE3:0:7} → Docs: run it twice [carries 1 folded]" "  carried by the next that passes"
has "$T/out" "${CE4:0:7}   fold: its tree has 1 finding(s)" "  a string the ref does not exempt, in the exempted file: folds"
has "$T/out" "${CE5:0:7} → Tool: sixty-two [carries 1 folded]" "  carried by the next that passes"
has "$T/out" "${CE6:0:7}   private: no published file changed" "  the exemption's own commit publishes nothing"
check "$(prun2 --topic exempted)" 0 "  publish --pr: the replay goes up"
TIPE=$(git -C "$PUB2" rev-parse --verify -q "refs/heads/$(proposed)")
check "$(git -C "$PUB2" log --reverse --format=%s "$TIPE~4..$TIPE" | tr '\n' '|')" \
      "Tool: fifty-nine|Tool: sixty|Docs: run it twice|Tool: sixty-two|" "  one public commit each, under their own subjects"
leaked=0; for c in $(git -C "$PUB2" rev-list "$TIPE~4..$TIPE"); do
  git -C "$PUB2" grep -qE "Harbourview (Hill|Lane)" "$c" && leaked=1; git -C "$PUB2" grep -q Harbourview "$c" -- README.md && leaked=1
done
check "$leaked" 0 "  no public tree holds an unexempted or taken-back string, nor the exempted one outside its file"
git -C "$R2" diff --binary HEAD "$BEFORE" | git -C "$R2" apply; rc "Project: back as it was, a fourth time"; up

echo "check-message: one message as the replay would scan it, when the private commit is made (D2)"
cm() { env -u CLAUDECODE python3 "$B/helloworld" check-message "$@" > "$T/out" 2>&1; echo $?; }
printf 'Why: it was slow.\n' > "$T/body"
check "$(cm --subject 'Tool: faster' --body-file "$T/body")" 0 "a clean subject and body pass"
has "$T/out" "clean: the subject and body would go public as written" "  and said"
check "$(cm --subject 'Wharf: the Gizmo host takes the runs')" 0 "a product name off the list passes (the owner's answer to D2)"
check "$(cm --subject 'Core: read session_id from the hook, as #12 said')" 0 "session_id is a word, a bare #12 this repo's own"
i=0
for v in "$P_SHA" "$P_REF" "$P_REPO" "$P_URL" "$P_UUID" "$P_SID"; do
  i=$((i+1)); case $i in 1) cat="commit sha";; 2|3|4) cat="cross-repo ref";; *) cat="session id";; esac
  printf 'After %s.\n' "$v" > "$T/body"
  check "$(cm --subject 'Tool: x' --body-file "$T/body")" 1 "a body with a $cat ($v): a finding"
  has "$T/out" "body:1: $cat — $v (the replay drops this body)" "  the replay would drop it"
  check "$(cm --subject "Tool: after $v")" 1 "a subject with a $cat: a finding"
  has "$T/out" "subject: $cat — $v (the replay refuses this subject)" "  the replay would refuse it"
done
printf 'Tool: faster\n\nWhy: it was slow.\n\n%s\n%s\n' "$CA1" "$CS" > "$T/msg"
check "$(cm --message-file "$T/msg")" 0 "--message-file: the trailers are dropped first, as the replay drops them"
check "$(printf 'Tool: on MyLaptop\n' | CLAUDECODE=1 python3 "$B/helloworld" check-message --message-file - 2>&1 > "$T/out"; echo $?)" 1 \
      "a private word in the subject, from stdin: a finding"
has "$T/out" "subject: private word — My…" "  masked in an agent's shell"
check "$(cm --body-file "$T/body")" 2 "no subject: a usage error"
for v in github.com/acme/tool/issues/4 github.com/acme/tool/commit/abc github.com/acme/tool/blob/main/x.py \
         https://github.com/acme/tool a/b/c#5; do
  check "$(cm --subject "Tool: see $v")" 1 "a subject with $v: a cross-repo ref"
done
printf 'Tool: faster\n\nWhy: it was slow.\n\n# On branch claude/MyLaptop/x\n# ------------------------ >8 ------------------------\nOZ diff\n' > "$T/msg"
check "$(cm --message-file "$T/msg")" 0 "a commit-msg hook's file: git's comment block and the diff below the scissors are cut"
printf 'Tool: faster\n\nDeployed: on MyLaptop\nStood-By: on MyLaptop\nMarked-By: on MyLaptop\nAsk-Session: %s\nRun-Owed: save:abcdef12:3\n' "$P_SID" > "$T/msg"
check "$(cm --message-file "$T/msg")" 0 "Deployed:, Stood-By:, Marked-By:, Ask-Session: and Run-Owed: are dropped with the trailers"
printf 'Tool: faster\n\nStood-Item: docs/d.md#D1 %s\n%s\n' "$(printf x | git hash-object --stdin | cut -c1-24)" "$CA1" > "$T/msg"
check "$(cm --message-file "$T/msg")" 0 "Stood-Item: too: its hash is no commit sha to refuse"
check "$(cm --message-file "$T/nothing-here")" 2 "a file it cannot read: exit 2, not a finding"
check "$(cm --subject 'Tool: x' --message-file "$T/msg")" 2 "--subject with --message-file: refused, not one ignored"

echo "check-message --range: /finish's curated commits meet the scan before the push (S7)"
# ec <subject> [body]: a commit on R2's current branch that changes a published file (one that
# changes none stays private and is never scanned), its sha printed.
ec() { echo "# $RANDOM$RANDOM" >> "$R2/tool.py"; git -C "$R2" commit -q -am "$1" ${2:+-m "$2"}; git -C "$R2" rev-parse HEAD; }
git -C "$R2" checkout -q -b s7-clean main
ec "Tool: faster" "Why: it was slow.

$CA1
$CS" > /dev/null
ec "wip: changes between turns, after $P_SHA" > /dev/null
ec "Wharf: the Orca host takes the runs" > /dev/null
git -C "$R2" commit -q --allow-empty -m "Notes: after $P_SHA"
check "$(cm --range main..s7-clean --repo "$R2")" 0 "a clean curated branch passes; Orca too, and the trailers are dropped"
has "$T/out" "clean: 2 commit(s) would go public as written, 1 checkpoint(s) skipped, 1 changing no published file" \
    "  the checkpoint and the private commit skipped: neither message goes public"
git -C "$R2" checkout -q -b s7-bad main
S_WORD=$(ec "Tool: works offline" "Tested on MyLaptop.")
S_SHA=$(ec "Tool: after $P_SHA")
S_REF=$(ec "Tool: the fix" "As $P_REF asked.")
S_SID=$(ec "Tool: from $P_SID")
S_OK=$(ec "Docs: how to run it")
check "$(cm --range main..s7-bad --repo "$R2")" 1 "a curated branch with a private word, a sha, a cross-repo ref and a session id: refused"
has "$T/out" "  ${S_WORD:0:7} Tool: works offline" "  the commit named"
has "$T/out" "    body:1: private word — MyLaptop (the replay drops this body)" "  a private word in a body: the hit"
has "$T/out" "  ${S_SHA:0:7}" "  the sha's commit named"
lacks "$T/out" "  ${S_SHA:0:7} Tool:" "  its refused subject not printed above its masked hit"
has "$T/out" "    subject: commit sha — $P_SHA (the replay refuses this subject)" "  a sha in a subject: the hit"
has "$T/out" "    body:1: cross-repo ref — $P_REF (the replay drops this body)" "  a cross-repo ref: the hit"
has "$T/out" "  ${S_SID:0:7}" "  the session id's commit named"
has "$T/out" "    subject: session id — $P_SID (the replay refuses this subject)" "  a session id: the hit"
has "$T/out" "4 of 5 commit(s) would not go public as written" "  counted, and the fix said"
check "$(sed -n "/${S_OK:0:7}/{n;p;}" "$T/out" | grep -c '^    ')" 0 "  the clean commit among them has no finding under it"
check "$(cm --range main..s7-bad --repo "$R2" --subject x)" 2 "--range with a message: a usage error"
NOLIST() { env -u HELLOWORLD_WORDLIST -u OPENSOURCE_WORDLIST HOME="$T/nohome" REGATTA_CONFIG="$T/noconf" "$@"; }
check "$(NOLIST env -u CLAUDECODE python3 "$B/helloworld" check-message --range main..s7-bad --repo "$R2" > "$T/out" 2>&1; echo $?)" 1 \
      "no word list on the Mac: the patterns still refuse"
check "$(grep -c 'no private word list' "$T/out")" 1 "  one line says the word list was skipped"
lacks "$T/out" "private word —" "  the private word passes, unscanned"
has "$T/out" "3 of 5 commit(s)" "  the sha, the ref and the session id still refused"
has "$T/out" "patterns only: no word list here" "  and the last line says the words were not checked"
check "$(NOLIST env -u CLAUDECODE python3 "$B/helloworld" check-message --subject 'Tool: faster' > "$T/out" 2>&1; echo $?)" 0 \
      "no word list, one clean message: passes, said once"
check "$(grep -c 'no private word list' "$T/out")" 1 "  one line"
check "$(HELLOWORLD_WORDLIST="$T/typo.txt" env -u CLAUDECODE python3 "$B/helloworld" check-message --subject 'Tool: x' > "$T/out" 2>&1; echo $?)" 2 \
      "a variable naming a missing list is refused, not skipped"
git init -q -b main "$T/s7-plain"; git -C "$T/s7-plain" -c user.name="Film Maker" -c user.email=maker@example.org commit -q --allow-empty -m "Tool: after $P_SHA"
check "$(cm --range main..HEAD --repo "$T/s7-plain")" 0 "a repo without .helloworld/: no public twin, nothing scanned"
has "$T/out" "no .helloworld/ at HEAD" "  and said"
check "$(HELLOWORLD_WORDLIST="$T/typo.txt" cm --range main..HEAD --repo "$T/s7-plain")" 0 \
      "  a broken word list never stops a repo with no twin: the list is not read there"
mkdir -p "$T/s7-none" "$T/s7-unborn"; git init -q "$T/s7-unborn"
check "$(cm --range main..HEAD --repo "$T/s7-none")" 2 "--repo not a git repo: exit 2, not a finding's 1"
check "$(cm --range main..HEAD --repo "$T/s7-unborn")" 2 "--repo with no commit: exit 2"
check "$(cm --range main --repo "$R2")" 2 "--range without ..: refused, it would scan the whole history"
mkdir -p "$T/s7-dl/regatta"; ln -s "$T/gone" "$T/s7-dl/regatta/helloworld"
check "$(env -u HELLOWORLD_WORDLIST -u OPENSOURCE_WORDLIST HOME="$T/nohome" REGATTA_CONFIG="$T/s7-dl/regatta" \
        env -u CLAUDECODE python3 "$B/helloworld" check-message --subject 'Tool: x' > "$T/out" 2>&1; echo $?)" 2 \
      "the config dir's helloworld folder a broken link: refused, not \"no list\""
git -C "$R2" checkout -q main

git clone -q "$PUB2" "$T/gh2"; git -C "$T/gh2" config user.name gh; git -C "$T/gh2" config user.email 7+gh@users.noreply.github.com
printf 'people:\n  - {name: "New Person"}\n' > "$T/gh2/CREDITS.yaml"; git -C "$T/gh2" add -A; git -C "$T/gh2" commit -qm "A credit"
git -C "$T/gh2" push -q origin main
P9=$(git -C "$PUB2" rev-parse main)
check "$(chk2)" 0 "a credit merged on GitHub: check passes"
has "$T/out" "no commit on origin/main's line has the public main's tree" "  and says the replay has no base"
has "$T/out" "publish --pr squashes, one commit" "  so a publish squashes"
has "$T/out" "pending: not counted — no commit has the public main's tree" "  pending: not counted without a base"
check "$(prun2)" 0 "publish --pr after a credit merged on GitHub: the span squashes"
check "$(proposed | grep -c '^claude/publish/.')" 1 "  the run named its branch"
SQ="refs/heads/$(proposed)"
check "$(git -C "$PUB2" rev-list --count "$P9..$SQ")" 1 "  one commit on the new public main"
# The run's day, read from the branch it named (both come from one `today`): the suite's clock
# can cross UTC midnight between the publish and this line.
check "$(git -C "$PUB2" log -1 --format=%s "$SQ")" "Publish $(proposed | cut -d/ -f3 | cut -c1-10)" "  under the run's title"
has "$T/gh.body" "squashed: no private commit has the public main's tree" "  the body says why"
python3 "$B/helloworld" publish "$R2" --squash > "$T/out" 2>&1
check "$?" 2 "--squash without --pr: a usage error"

echo "without GitHub (github-optional S3): a private repo whose forge is none"
git clone -q "$R" "$T/r0"; git -C "$T/r0" remote remove origin
python3 "$B/helloworld" check "$T/r0" > "$T/out" 2>&1; check "$?" 2 "check at its default ref, no origin: refused"
has "$T/out" "this repo's forge is \`none\`: there is no origin/main to build from. \`check <repo> --ref HEAD\`" "  in one line naming --ref HEAD"
check "$(grep -c . "$T/out")" 1 "  one line only"
python3 "$B/helloworld" check "$T/r0" --ref HEAD > "$T/out" 2>&1
lacks "$T/out" "forge is" "check --ref HEAD: the forge never comes up"

echo "the scan cache: per blob, the same findings as without it (twin-nightly)"
# A third scratch pair: published once, then a span that changes a file (a leak), keeps it (a
# commit outside the allowlist), reverts it, credits a name a file holds, leaks a second name and
# credits it after. Every replayed commit is scanned with and without the cache: same plan, same
# findings, same printed check, masked or not; and the cached run reads fewer blobs one by one.
R3="$T/nt"; PUB3="$T/nt-public.git"
git init -q --bare -b main "$T/nt-origin.git"; git init -q --bare -b main "$PUB3"
git init -q -b main "$R3"; git -C "$R3" config user.name "Film Maker"; git -C "$R3" config user.email maker@example.org
git -C "$R3" config commit.gpgsign false; git -C "$R3" remote add origin https://github.com/acme/night-private.git
printf '[url "%s"]\n\tinsteadOf = https://github.com/acme/night.git\n' "$PUB3" >> "$T/gitconfig"
printf '[url "%s"]\n\tinsteadOf = https://github.com/acme/night-private.git\n' "$T/nt-origin.git" >> "$T/gitconfig"
mkdir -p "$R3/.helloworld"; printf '# Night\n' > "$R3/README.md"; printf 'print(1)  # /Users/someone\n' > "$R3/tool.py"
printf 'people:\n' > "$R3/CREDITS.yaml"; printf 'a\n' > "$R3/notes.md"
printf 'README.md\ntool.py\nCREDITS.yaml\n' > "$R3/.helloworld/allowlist.txt"; echo https://github.com/acme/night.git > "$R3/.helloworld/remote"
printf 'tool.py:/Users/someone\n' > "$R3/.helloworld/exemptions.txt"
rc3() { git -C "$R3" add -A; git -C "$R3" commit -q -m "$1"; }
up3() { GIT_CONFIG_GLOBAL="$T/gitconfig" git -C "$R3" push -q origin main; }
rc3 "Docs: the first README"; up3
python3 "$T/answer.py" acme/night env -u CLAUDECODE GIT_CONFIG_GLOBAL="$T/gitconfig" python3 "$B/helloworld" publish "$R3" > "$T/out" 2>&1
check "$?" 0 "a third twin's first publish"
printf 'people:\n  - {name: "Zed Quill"}\n' > "$R3/CREDITS.yaml"; printf '# Night\nWith Zed Quill.\n' > "$R3/README.md"; rc3 "Credits: the driver"
printf 'print(1)  # /Users/someone\nprint(2)  # Harbourview\n' > "$R3/tool.py"; rc3 "Tool: a leak"
printf 'b\n' >> "$R3/notes.md"; rc3 "Project: notes"
printf 'print(1)  # /Users/someone\n' > "$R3/tool.py"; rc3 "Tool: the leak taken back"
printf '# Night\nWith Zed Quill and Ana Bell.\n' > "$R3/README.md"; rc3 "Docs: a second name"
printf 'people:\n  - {name: "Zed Quill"}\n  - {name: "Ana Bell"}\n' > "$R3/CREDITS.yaml"; rc3 "Credits: the second name"
printf 'print(1)  # /Users/someone\nprint(3)\n' > "$R3/tool.py"; rc3 "Tool: three"
up3
chk3() { GIT_CONFIG_GLOBAL="$T/gitconfig" python3 "$B/helloworld" check "$R3" "$@" 2>&1 | grep -v '^  lists: '; }
( unset CLAUDECODE; HELLOWORLD_NO_CACHE=1 chk3 > "$T/nocache.out" )
( unset CLAUDECODE; chk3 > "$T/cache.out" )
check "$(diff "$T/nocache.out" "$T/cache.out" > /dev/null; echo $?)" 0 "check: the same output, cached or not"
has "$T/cache.out" "3 commit(s) would go up, 1 folded, 1 private only" "  over a span that leaks, keeps, reverts and credits"
has "$T/cache.out" 'exemption used: tool.py: "/Users/someone" cleared 1' "  the exemption's count, cached"
( export CLAUDECODE=1; HELLOWORLD_NO_CACHE=1 chk3 > "$T/nocache.out" )
( export CLAUDECODE=1; chk3 > "$T/cache.out" )
check "$(diff "$T/nocache.out" "$T/cache.out" > /dev/null; echo $?)" 0 "  masked, in an agent's shell: the same"
cat > "$T/cacheunit.py" <<'PY'
import importlib.machinery as m, importlib.util as u, os, sys
sp = u.spec_from_loader("helloworld", m.SourceFileLoader("helloworld", sys.argv[1]))
mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
calls = []
real = mod.subprocess.run
def run(cmd, *a, **k):
    if "cat-file" in cmd and "blob" in cmd:
        calls.append(cmd)
    return real(cmd, *a, **k)
mod.subprocess.run = run
def plan(cached):
    os.environ.pop("HELLOWORLD_NO_CACHE", None) if cached else os.environ.__setitem__("HELLOWORLD_NO_CACHE", "1")
    for c in (mod._BLOBS, mod._TEXTS, mod._FILE_SCANS, mod._RX):
        c.clear()
    del calls[:]
    b = mod.build(sys.argv[2], "main", check_only=True)
    parent = mod.git(b["repo"], "rev-parse", "refs/remotes/pub/main").stdout.strip()
    p = mod.replay_plan(b, parent)
    scans = [mod.scan(b["repo"], *(lambda t: (t["paths"], t["files"]))(mod.public_tree_at(b["repo"], s["sha"], {})), b["ex"], b["words"])
             for s in p["steps"]]
    return repr((p, scans)), len(calls)
a, na = plan(False)
c, nc = plan(True)
print(a == c, nc < na, "private word" in a)
PY
git -C "$R3" fetch -q "$PUB3" main:refs/remotes/pub/main
check "$(GIT_CONFIG_GLOBAL="$T/gitconfig" env -u CLAUDECODE python3 "$T/cacheunit.py" "$B/helloworld" "$R3")" "True True True" \
      "  in process: the same plan and findings for every step, fewer single blob reads, findings among them"

# The replay's memory: a tree per commit of the span, so each keeps its published files alone, commits with the
# same ones share them, and no file body outlives the tree it was in (3,700 commits took 12 GB, 2026-12-28).
cat > "$T/memunit.py" <<'PY'
import importlib.machinery as m, importlib.util as u, sys
sp = u.spec_from_loader("helloworld", m.SourceFileLoader("helloworld", sys.argv[1]))
mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
b = mod.build(sys.argv[2], "main", check_only=True)
cache, by_tree, shared = {}, {}, True
line = mod.git(b["repo"], "rev-list", "--first-parent", b["head"]).stdout.split()
trees = [t for t in (mod.public_tree_at(b["repo"], c, cache) for c in line) if t]
for t in trees:
    shared = shared and by_tree.setdefault(t["tree"], t["files"]) is t["files"]
only = all(set(t["files"]) == set(t["paths"]) for t in trees)
private = any(set(mod.entries(b["repo"], c)) - set(t["paths"]) for c, t in zip(line, trees))
parent = mod.git(b["repo"], "rev-parse", "refs/remotes/pub/main").stdout.strip()
p = mod.replay_plan(b, parent)
seen = set()
real = mod.forget_blobs
def forget(live):
    real(live)
    seen.add(set(mod._BLOBS) | set(mod._TEXTS) <= live)
mod.forget_blobs = forget
mod.replay_plan(b, parent)
print(only and private, shared and len(by_tree) < len(trees), len(p["steps"]) > 1 and seen == {True})
PY
check "$(GIT_CONFIG_GLOBAL="$T/gitconfig" env -u CLAUDECODE python3 "$T/memunit.py" "$B/helloworld" "$R3")" "True True True" \
      "  the replay keeps the published files alone, one set for the commits that share it, and drops a gone file's body"

echo "the nightly: .helloworld/nightly says the mode, the config dir which checkouts this host runs"
confunit() { python3 -c '
import importlib.machinery as m, importlib.util as u, sys
sp = u.spec_from_loader("helloworld", m.SourceFileLoader("helloworld", sys.argv[1]))
mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
try:
    c = mod.nightly_conf(sys.argv[2].replace("|", "\n"), "x")
    print(c["mode"], ",".join(c["checks"]) or "-")
except mod.Refused as e:
    print("refused:", str(e).split(": ", 1)[1])' "$B/helloworld" "$1"; }
check "$(confunit 'mode: off')" "off -" "mode off"
check "$(confunit 'mode: pr')" "pr -" "mode pr"
check "$(confunit '# the twin merges on green|mode: on-green  # the owner, 2026-10-31|main-check: ci/circleci: linux')" \
      "on-green ci/circleci: linux" "mode on-green, a main-check whose context holds a colon, comments stripped"
check "$(confunit 'mode: on-green|main-check: a|main-check: b')" "on-green a,b" "  main-check more than once"
check "$(confunit 'mode: on-green|twin-check: check')" "on-green -" "  twin-check lines"
check "$(confunit 'mode: merge')" "refused: mode 'merge' is none of off, pr, on-green" "a bad mode: refused"
check "$(confunit 'mode: On-Green')" "refused: mode 'On-Green' is none of off, pr, on-green" "  its case too"
check "$(confunit 'mode: pr|mode: on-green')" "refused: mode is given twice" "a mode twice: refused"
check "$(confunit 'main-check: ci/circleci: linux')" "refused: no \`mode:\` line (off, pr, on-green)" "no mode: refused"
check "$(confunit 'mode: pr|merge: yes')" "refused: 'merge: yes' is not \`mode: off|pr|on-green\`, \`main-check: <context>\`, \`twin-check: <name>\`, \`release-version: <twin path>\` or \`release: <workflow> <store>:<id>\`" "an unknown key: refused"
check "$(confunit 'on-green')" "refused: 'on-green' is not \`mode: off|pr|on-green\`, \`main-check: <context>\`, \`twin-check: <name>\`, \`release-version: <twin path>\` or \`release: <workflow> <store>:<id>\`" "  a bare word"

mkdir -p "$T/nbin" "$T/config/helm"
echo acme/logbook > "$T/config/helm/logbook-repo"
# The nightly's gh: the PR's checks and main's from variables, a merge that moves the twin's main
# the way a rebase merge of a branch on top of main does, an issue recorded with its body.
cat > "$T/nbin/gh" <<EOF
#!/bin/sh
echo "\$*" >> "$T/ngh.log"
tip() { git -C "$PUB3" for-each-ref --format='%(objectname)' refs/heads/claude/publish | tail -1; }
case "\$1 \$2" in
  "api user") printf '%s\n' "\${FAKE_ACTOR:-acme-bot}"; exit 0 ;;
  "api repos/acme/night") case "\$*" in *permissions*) echo admin,push ;; *) echo "false false" ;; esac; exit 0 ;;
  "api -X") exit 0 ;;
esac
case "\$*" in
  "api repos/acme/night-private/commits/"*/status) [ -n "\${FAKE_MAIN_FAIL:-}" ] && { echo "gh: HTTP 502" >&2; exit 1; }; [ -z "\${FAKE_MAIN-x}" ] && { echo '{"statuses": []}'; exit 0; }; printf '{"statuses": [{"context": "ci/circleci: linux", "state": "%s"}]}\n' "\${FAKE_MAIN-success}"; exit 0 ;;
  "api repos/acme/night-private/commits/"*/check-runs) [ -n "\${FAKE_MAIN_FAIL:-}" ] && { echo "gh: HTTP 502" >&2; exit 1; }; echo '{"check_runs": []}'; exit 0 ;;
  "pr list"*"--state closed"*) [ -n "\${FAKE_CLOSED:-}" ] && echo "\$FAKE_CLOSED"; exit 0 ;;
  "pr list"*) [ -n "\${FAKE_LIST:-}" ] && echo "\$FAKE_LIST"; exit 0 ;;
  "pr create"*) while [ \$# -gt 0 ]; do [ "\$1" = --head ] && echo "\$2" > "$T/ngh.head"; shift; done; echo https://github.com/acme/night/pull/9; exit 0 ;;
  "pr view"*) st=OPEN; [ -f "$T/ngh.merged" ] && st=MERGED; [ -n "\${FAKE_PR_STATE:-}" ] && st=\$FAKE_PR_STATE
    roll=\$(printf '{"__typename": "CheckRun", "name": "check", "status": "%s", "conclusion": "%s"}' "\${FAKE_STATUS-COMPLETED}" "\${FAKE_CONCLUSION-SUCCESS}")
    [ -n "\${FAKE_DUP:-}" ] && roll="\$roll, {\"__typename\": \"CheckRun\", \"name\": \"check\", \"status\": \"COMPLETED\", \"conclusion\": \"\$FAKE_DUP\"}"
    [ -n "\${FAKE_EMPTY:-}" ] && roll=""
    printf '{"state": "%s", "headRefOid": "%s", "statusCheckRollup": [%s]}\n' "\$st" "\${FAKE_HEAD:-\$(tip)}" "\$roll"; exit 0 ;;
  "pr merge"*) [ -n "\${FAKE_MERGE_FAIL:-}" ] && { echo "GraphQL: Protected branch rules not configured for this branch" >&2; exit 1; }
    git -C "$PUB3" update-ref refs/heads/main "\$(tip)"; touch "$T/ngh.merged"; exit 0 ;;
  "issue list"*) [ -f "$T/ngh.open" ] && cat "$T/ngh.open" || echo '[]'; exit 0 ;;
  "issue create"*) while [ \$# -gt 0 ]; do [ "\$1" = --body-file ] && cp "\$2" "$T/issue.body"; shift; done; echo https://github.com/acme/logbook/issues/3; exit 0 ;;
  "issue close"*) [ -n "\${FAKE_CLOSE_FAIL:-}" ] && { echo "gh: HTTP 502" >&2; exit 1; }
    num=\$3; python3 -c 'import json,sys
p,n=sys.argv[1],int(sys.argv[2])
try: d=json.load(open(p))
except Exception: d=[]
json.dump([i for i in d if i.get("number")!=n], open(p,"w"))' "$T/ngh.open" "\$num"; exit 0 ;;
esac
echo "fake gh: no answer for \$*" >&2; exit 1
EOF
chmod +x "$T/nbin/gh"
night() { GIT_CONFIG_GLOBAL="$T/gitconfig" PATH="$T/nbin:$PATH" HELLOWORLD_NIGHTLY_POLL=0 env -u REGATTA_UNATTENDED -u CLAUDE_UNATTENDED -u CLAUDECODE -u CI -u GITHUB_ACTIONS -u CIRCLECI \
          python3 "$B/helloworld" nightly "$@" > "$T/out" 2>&1; echo $?; }
nclean() { rm -f "$T/ngh.log" "$T/ngh.merged" "$T/issue.body" "$T/ngh.head"
           for r in $(git -C "$PUB3" for-each-ref --format='%(refname)' refs/heads/claude); do git -C "$PUB3" update-ref -d "$r"; done; }
setmode() { printf '%s\n' "$@" > "$R3/.helloworld/nightly"; rc3 "Project: nightly $1"; up3; }
merges() { cat "$T/ngh.log" 2>/dev/null | grep -c '^pr merge'; }
nclean
check "$(night)" 0 "no repo given and no helloworld/nightly-repos: nothing runs"
has "$T/out" "no repo to publish on this host" "  said in one line"
check "$(CLAUDECODE=1 GIT_CONFIG_GLOBAL="$T/gitconfig" env -u REGATTA_UNATTENDED -u CLAUDE_UNATTENDED -u CI -u GITHUB_ACTIONS -u CIRCLECI python3 "$B/helloworld" nightly "$R3" > "$T/out" 2>&1; echo $?)" 2 "a real night inside an agent's shell: refused"
has "$T/out" "--dry-run\` is the agent's" "  --dry-run is the agent's"
check "$(GIT_CONFIG_GLOBAL="$T/gitconfig" env -u CLAUDECODE -u CI -u GITHUB_ACTIONS -u CIRCLECI -u CLAUDE_UNATTENDED REGATTA_UNATTENDED=1 python3 "$B/helloworld" nightly "$R3" > "$T/out" 2>&1; echo $?)" 2 "an unattended run (REGATTA_UNATTENDED) of a real night: refused"
has "$T/out" "never an agent's shell (REGATTA_UNATTENDED is set)" "  by the unattended marker, not a CI one"
check "$(GIT_CONFIG_GLOBAL="$T/gitconfig" env -u CLAUDECODE CI=true python3 "$B/helloworld" nightly "$R3" > "$T/out" 2>&1; echo $?)" 2 "on a CI runner: refused, the word list lives on the Macs"
check "$(night "$R3")" 0 "no .helloworld/nightly at origin/main: off"
has "$T/out" "mode off" "  says so"
check "$(git -C "$PUB3" for-each-ref refs/heads/claude | wc -l | tr -d ' ')" 0 "  and pushes nothing"
setmode "mode: merge"
check "$(night "$R3")" 1 "a bad mode: held, never read as off or a merge"
has "$T/out" "held: its nightly config: .helloworld/nightly at origin/main: mode 'merge' is none of off, pr, on-green" "  naming the line"
has "$T/out" "filed on the logbook: https://github.com/acme/logbook/issues/3" "  and filed on the logbook (helm/logbook-repo)"
has "$T/ngh.log" "issue create --repo acme/logbook --title helloworld nightly: acme/night held" "  one issue per twin, by its public name"
nclean; setmode "mode: pr"
check "$(night "$R3")" 0 "mode pr: publish --pr, no merge"
has "$T/out" "proposed: https://github.com/acme/night/pull/9 — the owner's merge is the publish" "  the PR named"
check "$(merges)" 0 "  gh pr merge never called"
check "$(cat "$T/ngh.head")" "claude/publish/$(date -u +%F)-nightly" "  the branch's topic is nightly"
nclean; setmode "mode: on-green" "main-check: ci/circleci: linux"
mkdir -p "$T/config/helloworld"; echo "$R3" > "$T/config/helloworld/nightly-repos"
check "$(night --dry-run)" 0 "--dry-run, the host's helloworld/nightly-repos: the plan, nothing pushed"
has "$T/out" "== $R3" "  the checkout from the config dir"
has "$T/out" "mode on-green: publish --pr, then merge on green: the twin PR's checks and main's ci/circleci: linux" "  the mode and the plan"
has "$T/out" "pending: " "  the check's backlog line"
has "$T/out" "main's ci/circleci: linux on $(git -C "$R3" rev-parse --short=7 main): green" "  main's check, read now"
has "$T/out" "merge actor: acme-bot (may admin,push on acme/night)" "  the merge actor and its rights on the twin"
has "$T/out" "merge actor judged: its login and name hold no private word" "  and its names judged"
hw_h=$(python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())" "$B/../../regatta/hooks")
hwrole() { printf '{"repos": {}, "roles": {"publish": %s}}\n' "$1" > "$T/roles.json"; }
hwrole "[\"host-b\", \"$hw_h\"]"; check "$(CLAUDE_REPOS_JSON="$T/roles.json" night) $(wc -l < "$T/out" | tr -d ' ')" "0 1" "the registry's role publish names another host: exit 0 with one line, though this host's nightly-repos lists a checkout"
has "$T/out" "role publish runs on host-b" "  the line"
check "$(git -C "$PUB3" for-each-ref refs/heads/claude | wc -l | tr -d ' ')" 0 "  and pushes nothing"
hwrole '[]'; check "$(CLAUDE_REPOS_JSON="$T/roles.json" night)" 2 "  a closed role: refused"
has "$T/out" "role publish is closed" "  saying so"
# (the fetch time is kept in the log dir: the case's own, never this login's)
mkdir -p "$T/config/regatta"; echo "$T/logs" > "$T/config/regatta/log-dir"
# a night missed while the host was down starts at its boot, before any fetch: it fetches the registry and asks again
git init -q -b main "$T/reg-o"; hwrole '["host-b"]'; cp "$T/roles.json" "$T/reg-o/repos.json"; git -C "$T/reg-o" add repos.json
git -C "$T/reg-o" -c user.name=t -c user.email=maker@example.org commit -qm reg; git clone -q "$T/reg-o" "$T/reg"; sleep 1; boot=$(date +%s); sleep 1
check "$(CLAUDE_REPOS_JSON="$T/reg/repos.json" REGATTA_BOOTED_AT=$boot night --dry-run) $(grep -c 'role publish is closed' "$T/out")" "0 1" "a registry not fetched since the boot: the role reads closed (a dry run says so and waits for nothing)"
check "$(CLAUDE_REPOS_JSON="$T/reg/repos.json" REGATTA_BOOTED_AT=$boot night)" 0 "  a night at that boot: the registry fetched, the role asked again"
has "$T/out" "fetching it and asking again for up to 30 min" "  the wait said as it begins"
has "$T/out" "role publish runs on host-b" "  and its line decides"
check "$(night --dry-run --no-replay)" 0 "--dry-run --no-replay: the same verdict"
has "$T/out" "pending: not counted (--no-replay)" "  the commits a publish would send up left out"
check "$(grep -c '  replay: ' "$T/out")" 0 "  and never planned"
check "$(night --no-replay)" 2 "--no-replay on a real night: a usage error"
check "$(FAKE_ACTOR=zq-machine night --dry-run)" 1 "--dry-run with a merge actor whose login is a private word: fails, so --schedule would not load"
has "$T/out" "merge actor judged: the merging gh account's login holds a private word" "  saying which"
check "$(printf 'acme-bot\tZed Quill' > "$T/actor"; FAKE_ACTOR="$(cat "$T/actor")" night --dry-run)" 1 "  its name a private word: fails too"
has "$T/out" "the merging gh account's name holds a private word" "  the name named"
has "$T/out" "a held night files on: acme/logbook" "  where a held night files"
check "$(git -C "$PUB3" for-each-ref refs/heads/claude | wc -l | tr -d ' ')" 0 "  nothing pushed"
check "$(CLAUDECODE=1 GIT_CONFIG_GLOBAL="$T/gitconfig" PATH="$T/nbin:$PATH" env -u REGATTA_UNATTENDED -u CLAUDE_UNATTENDED -u CI -u GITHUB_ACTIONS -u CIRCLECI python3 "$B/helloworld" nightly --dry-run > /dev/null 2>&1; echo $?)" 0 "  --dry-run inside an agent's shell: allowed"
nclean
check "$(FAKE_CONCLUSION=FAILURE night)" 1 "on-green, the twin PR's check red: held"
has "$T/out" "held: red: the twin PR's check — nothing merged" "  naming the check"
check "$(merges)" 0 "  no merge"
nclean
check "$(FAKE_MAIN=failure night)" 1 "on-green, main's ci/circleci: linux red: held"
has "$T/out" "red: main's ci/circleci: linux on $(git -C "$R3" rev-parse --short=7 main) (red)" "  naming main's check"
check "$(merges)" 0 "  no merge"
nclean
check "$(FAKE_STATUS=IN_PROGRESS night --wait 0)" 1 "on-green, a check still running past --wait: held"
has "$T/out" "not green within 0 min: still waiting on the twin PR's check" "  naming what it waited on"
nclean
check "$(FAKE_HEAD=0123456789abcdef0123456789abcdef01234567 night)" 1 "on-green, the PR's head is not what the gate pushed: held"
nclean
check "$(FAKE_MERGE_FAIL=1 night)" 1 "on-green, green but the merge refused (branch rules, the actor's rights): held"
has "$T/out" "green, but the merge was refused: GraphQL: Protected branch rules" "  gh's words in the record"
nclean
check "$(FAKE_DUP=FAILURE night)" 1 "on-green, two checks named alike, one red: held, not read as green"
nclean
check "$(FAKE_EMPTY=1 night --wait 0)" 1 "on-green, no check on the twin PR by the end of the wait: held"
has "$T/out" "still waiting on any check on the twin PR" "  saying so"
nclean
check "$(FAKE_MAIN= night --wait 0)" 1 "on-green, main's check never reported: held at the end of the wait"
has "$T/out" "still waiting on main's ci/circleci: linux" "  naming it"
nclean
check "$(FAKE_MAIN_FAIL=1 night --wait 0)" 1 "on-green, main's checks unread: waited on, then held"
has "$T/out" "main's ci/circleci: linux (unread (gh: HTTP 502))" "  with GitHub's words"
nclean
check "$(FAKE_PR_STATE=CLOSED night)" 1 "on-green, the twin PR closed meanwhile: held"
has "$T/out" "is closed" "  saying so"
nclean; setmode "mode: on-green" "main-check: ci/circleci: linux" "twin-check: dco"
check "$(night --wait 0)" 1 "on-green, a twin-check not reported yet: waited on, not passed over"
has "$T/out" "still waiting on the twin PR's dco (not reported yet)" "  naming it"
check "$(FAKE_LIST=https://github.com/acme/night/pull/9 night --wait 0)" 1 "  the next night, the same tree's PR still open (not proposed twice): held again while dco is missing"
check "$(cat "$T/ngh.log" | grep -c '^pr create')" 1 "  one PR in all"
setmode "mode: on-green" "main-check: ci/circleci: linux"
nclean
check "$(FAKE_CONCLUSION=FAILURE night)" 1 "a night held red, its PR opened by a public login"
check "$(FAKE_ACTOR=zq-machine FAKE_LIST=https://github.com/acme/night/pull/9 night)" 1 "  the next night on another Mac, green, the merger a private word (the open road scans no PR author): held"
has "$T/out" "held: the merging gh account's login holds a private word, and the merge would publish it" "  saying why"
check "$(merges)" 0 "  no merge"
lacks "$T/issue.body" "zq-machine" "  the issue names no account"
nclean
check "$(FAKE_CONCLUSION=FAILURE night)" 1 "a night held red"
check "$(FAKE_CLOSED=https://github.com/acme/night/pull/9 night)" 1 "  the next night, its PR closed by hand: held, never opened again by a night"
has "$T/out" "its PR was closed (https://github.com/acme/night/pull/9), and a nightly run opens no closed one again" "  saying so"
check "$(cat "$T/ngh.log" | grep -c '^pr create')" 1 "  no second PR"
check "$(FAKE_LIST=https://github.com/acme/night/pull/9 night)" 0 "  the next night, its PR still open and now green: merged, not proposed again"
check "$(cat "$T/ngh.log" | grep -c '^pr create')" 1 "  one PR in all"
has "$T/out" "nothing to propose — branch claude/publish/" "  the open road"
has "$T/out" "merged on green: https://github.com/acme/night/pull/9 (read back)" "  read back"
has "$T/ngh.log" "pr merge https://github.com/acme/night/pull/9 --rebase --match-head-commit $(cat "$T/ngh.head" | xargs git -C "$PUB3" rev-parse)" \
    "  a rebase merge, pinned to the head the gate pushed"
check "$(git -C "$PUB3" rev-parse 'main^{tree}')" "$(GIT_CONFIG_GLOBAL="$T/gitconfig" python3 -c '
import importlib.machinery as m, importlib.util as u, sys
sp = u.spec_from_loader("helloworld", m.SourceFileLoader("helloworld", sys.argv[1]))
mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
f = mod.entries(sys.argv[2], "main"); p, _ = mod.allowlist(mod.blob(sys.argv[2], f[".helloworld/allowlist.txt"][2]).decode(), f)
print(mod.write_tree(sys.argv[2], p, f))' "$B/helloworld" "$R3")" "  the twin's main has the private main's published tree"
nclean
check "$(night)" 0 "the next night with nothing new: quiet"
has "$T/out" "nothing to publish: the twin's main has this tree" "  one line"
check "$(cat "$T/ngh.log" 2>/dev/null | grep -c '^pr create')" 0 "  no PR"
# issue loop S13: held night closes at the next published night (merged on green or up-to-date twin), never on mode: pr alone
echo '[{"number": 3, "title": "helloworld nightly: acme/night held", "url": "https://github.com/acme/logbook/issues/3"}]' > "$T/ngh.open"
nclean; setmode "mode: pr"
printf 'print(1)  # /Users/someone\n' >> "$R3/tool.py"; rc3 "Tool: advance for mode pr"; up3
check "$(night)" 0 "held night still open on mode: pr (PR proposed, not yet published)"
check "$(cat "$T/ngh.log" 2>/dev/null | grep -c '^issue close')" 0 "  issue close not called"
nclean; setmode "mode: on-green" "main-check: ci/circleci: linux"
check "$(night)" 0 "next published night: closes the held night issue"
has "$T/out" "closed held night: https://github.com/acme/logbook/issues/3" "  names the closed issue"
check "$(cat "$T/ngh.log" 2>/dev/null | grep -c '^issue close')" 1 "  closed once"
nclean
check "$(night)" 0 "subsequent clean night with nothing open: idempotent"
check "$(cat "$T/ngh.log" 2>/dev/null | grep -c '^issue close')" 0 "  0 extra closes"
echo '[{"number": 4, "title": "helloworld nightly: acme/night held", "url": "https://github.com/acme/logbook/issues/4"},
       {"number": 5, "title": "helloworld nightly: '"$(basename "$R3")"' held", "url": "https://github.com/acme/logbook/issues/5"}]' > "$T/ngh.open"
nclean
check "$(night)" 0 "an up-to-date twin (state none) closes held night issues under both twin name and repo basename"
has "$T/out" "closed held night: https://github.com/acme/logbook/issues/4" "  closed twin-named issue"
has "$T/out" "closed held night: https://github.com/acme/logbook/issues/5" "  closed basename-named issue (from nightly_at failure)"
rm -f "$T/ngh.open"
printf 'print(1)  # /Users/someone\nprint(4)  # Harbourview\n' > "$R3/tool.py"; rc3 "Tool: a second leak"; up3
nclean
check "$(night)" 1 "the gate refuses the publish: held"
has "$T/out" "held: the gate refused the publish" "  said"
has "$T/issue.body" "tool.py:2: private word — Ha…" "  the issue carries the run's last lines"
lacks "$T/issue.body" "Harbourview" "  its private words masked, though the run itself is not in an agent's shell"
rm "$T/config/helm/logbook-repo"; nclean
check "$(night)" 1 "  without a logbook: still held"
has "$T/out" "no issue filed: $T/config/helm/logbook-repo names no owner/name" "  and says no issue was filed"
check "$(python3 -c '
import importlib.machinery as m, importlib.util as u, sys
sp = u.spec_from_loader("helloworld", m.SourceFileLoader("helloworld", sys.argv[1]))
mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
print(mod.masked("by OZ and Zed at Harbourview", mod.words_regex(["OZ", "Zed", "Harbourview"])))' "$B/helloworld")" "by … and … at Ha…" \
      "the logbook mask: a short private word cut whole"
echo "install.sh --schedule: the nightly's launchd agent, loaded only where its dry run passes"
I="$(cd "$B/.." && pwd)/install.sh"
# launchctl's own answers: a job not loaded is 113 in its words, a loaded one its state
cat > "$T/lc" <<EOF
#!/bin/sh
echo "\$*" >> "$T/lc.log"
case "\$1" in
  bootstrap) : > "$T/lc.on" ;;
  bootout) rm -f "$T/lc.on" ;;
  print) [ -e "$T/lc.on" ] || { echo "Could not find service" >&2; exit 113; }; printf '\tstate = not running\n' ;;
esac
EOF
chmod +x "$T/lc"
inst() { GIT_CONFIG_GLOBAL="$T/gitconfig" PATH="$T/nbin:$PATH" HELLOWORLD_LAUNCH_DIR="$T/la" HELLOWORLD_LAUNCHCTL="$T/lc" HELLOWORLD_JOB_DIR="${JOB:-$(cd "$B/.." && pwd)}" \
         HELLOWORLD_NIGHTLY_POLL=0 env -u REGATTA_UNATTENDED -u CLAUDE_UNATTENDED -u CI -u GITHUB_ACTIONS -u CIRCLECI sh "$I" "$@" > "$T/out" 2>&1; echo $?; }
PL="$T/la/dev.regatta.helloworld-nightly.plist"
mv "$T/config/helloworld/nightly-repos" "$T/nightly-repos.off"
check "$(GIT_CONFIG_GLOBAL="$T/gitconfig" PATH="$T/nbin:$PATH" HELLOWORLD_LAUNCH_DIR="$T/la" HELLOWORLD_LAUNCHCTL="$T/lc" env -u CLAUDE_UNATTENDED REGATTA_UNATTENDED=1 sh "$I" --schedule > "$T/out" 2>&1; echo $?)" 2 "--schedule from an unattended run: refused, the owner's step"
has "$T/out" "not loading the nightly from an unattended run" "  saying so"
check "$(inst --schedule)" 1 "--schedule with no helloworld/nightly-repos: refused"
has "$T/out" "no repo to publish on this host" "  saying why"
mv "$T/nightly-repos.off" "$T/config/helloworld/nightly-repos"
check "$(inst --schedule)" 1 "--schedule while a night would be held (the gate refuses main): refused"
has "$T/out" "its dry run did not pass (exit 1" "  the dry run's verdict"
printf 'print(1)  # /Users/someone zebrafish\n' > "$R3/tool.py"; rc3 "Tool: a private word"; up3; { cat "$HELLOWORLD_WORDLIST"; echo zebrafish; } > "$T/words.z"
check "$(HELLOWORLD_WORDLIST="$T/words.z" inst --schedule) $(tail -n 1 "$T/out" | grep -c 'tool.py:1: private word — ze…') $(grep -c zebrafish "$T/out")" "1 1 0" "  a private word it found: named by file and line, never printed whole"
cp "$R3/.helloworld/nightly" "$T/nightly.keep"; setmode "mode: on-green" "main-chek: zebrafish"
check "$(HELLOWORLD_WORDLIST="$T/words.z" inst --schedule) $(tail -n 1 "$T/out" | grep -c "held: its nightly config: .*'main-chek: ze…'") $(grep -c zebrafish "$T/out")" "1 1 0" "  one in a nightly line that does not read: masked too"
cp "$T/nightly.keep" "$R3/.helloworld/nightly"; printf 'fix the zebrafish parser\n' > "$R3/.helloworld/messages"
printf 'print(1)  # /Users/someone\n' > "$R3/tool.py"; rc3 "Project: a messages line that does not read"; up3
check "$(HELLOWORLD_WORDLIST="$T/words.z" inst --schedule) $(tail -n 1 "$T/out" | grep -c "could not tell: Refused: .helloworld/messages: 'fix the ze… parser'") $(grep -c zebrafish "$T/out")" "1 1 0" "  and in a messages line"
rm "$R3/.helloworld/messages"
setmode "mode: on-green" "main-check: ci/circleci: linux" "release-version: pkg/package.json" "release: publish.yml vscode-marketplace:acme.tool"
check "$(inst --schedule) $(tail -n 1 "$T/out" | grep -c "(exit 1: release-version: pkg/package.json")" "1 1" "--schedule where a release setting fails the dry run: the last line names it"
cp "$T/nightly.keep" "$R3/.helloworld/nightly"
check "$([ -e "$PL" ] && echo written || echo none)" none "  and no plist"
printf 'print(1)  # /Users/someone\n' > "$R3/tool.py"; rc3 "Tool: the second leak taken back"; up3
mkdir -p "$T/oldjob/bin"; printf 'import sys\nsys.exit("usage: helloworld: invalid choice")\n' > "$T/oldjob/bin/helloworld"
check "$(JOB="$T/oldjob" inst --schedule)" 1 "--schedule where the copy the plist would run has no nightly: refused"
check "$([ -e "$PL" ] && echo written || echo none)" none "  and no plist"
hwrole '["host-b"]'; check "$(CLAUDE_REPOS_JSON="$T/roles.json" inst --schedule) $([ -e "$PL" ] && echo written || echo none)" "1 none" "--schedule on a host the registry's role publish leaves out: refused"
has "$T/out" "role publish runs on host-b" "  naming the home"
hwrole "[\"host-b\", \"$hw_h\"]"; check "$(CLAUDE_REPOS_JSON="$T/roles.json" inst --schedule) $([ -e "$PL" ] && echo written || echo none)" "0 written" "  on a standby: loaded"
check "$(inst --remove)" 0 "  (removed)"
check "$(FAKE_ACTOR=zq-machine inst --schedule) $(tail -n 1 "$T/out" | grep -c "(exit 1: merge actor judged: the merging gh account's login holds a private word")" "1 1" "--schedule where a dry run fails on no finding: the last line says on what"
check "$(inst --schedule)" 0 "--schedule once the dry run passes: loaded"
check "$(python3 -c 'import plistlib,sys; p=plistlib.load(open(sys.argv[1],"rb")); a=p["ProgramArguments"]; print(a[0].endswith("modules/helloworld/bin/helloworld"), a[1:], p["StartCalendarInterval"], p["StandardOutPath"])' "$PL")" \
      "True ['nightly'] {'Hour': 3, 'Minute': 30} $T/logs/helloworld/nightly.log" "  bin/helloworld nightly at 03:30, its log in the core's log dir"
has "$T/lc.log" "bootstrap gui/$(id -u) $PL" "  bootstrapped"
cp "$T/lc" "$T/lc.idle"; printf '#!/bin/sh\necho "$*" >> "%s"\n[ "$1" != print ] || printf "\\tstate = running\\n"\n' "$T/lc.run" > "$T/lc"
check "$(inst --schedule) $(grep -c 'boot' "$T/lc.run")" "0 0" "  a nightly running now: neither unloaded nor loaded again"
has "$T/out" "the nightly is running now, so left as it is loaded" "  said"
: > "$T/lc.run"; printf '#!/bin/sh\necho "$*" >> "%s"\n[ "$1" != print ] || { echo "systemctl did not answer" >&2; exit 113; }\n' "$T/lc.run" > "$T/lc"
check "$(inst --schedule) $(grep -c 'boot' "$T/lc.run")" "1 0" "  whether it runs does not read: refused, neither unloaded nor loaded again"
has "$T/out" "whether it runs now did not read (exit 113: systemctl did not answer)" "  said"; cp "$T/lc.idle" "$T/lc"
check "$(HELLOWORLD_WORDLIST="$T/no-list" inst --schedule)" 1 "  no word list: refused"
check "$(tail -n 1 "$T/out" | grep -c 'the gate is not ready here: no word list')" 1 "  the last line, all a node's up shows, names it"
check "$(inst --check)" 0 "--check: the gate's needs and the schedule"
has "$T/out" "nightly:    $R3" "  the host's repos"
check "$(inst --remove)" 0 "--remove"
check "$([ -e "$PL" ] && echo written || echo none)" none "  the plist is gone"
# off a Mac (a yard node): the same plist through wharf-runs' own systemd-launchctl, over a stand-in systemctl
printf '#!/bin/sh\necho "$*" >> "%s"\n[ "$2" != show ] || printf "Id=%%s\\nLoadState=not-found\\nActiveState=inactive\\n\\n" "$3" "$4"\n' "$T/sd.log" > "$T/sdctl"; chmod +x "$T/sdctl"; mv "$T/lc.log" "$T/lc.mac"
linst() { GIT_CONFIG_GLOBAL="$T/gitconfig" PATH="$T/nbin:$PATH" HELLOWORLD_UNAME=Linux HELLOWORLD_LAUNCH_DIR="$T/la" HELLOWORLD_JOB_DIR="$(cd "$B/.." && pwd)" HELLOWORLD_NIGHTLY_POLL=0 \
          SYSTEMD_LAUNCHCTL_SYSTEMCTL="$T/sdctl" SYSTEMD_LAUNCHCTL_RUN="$T/sdctl" SYSTEMD_LAUNCHCTL_UNITS="$T/sdunits" \
          env -u HELLOWORLD_LAUNCHCTL -u REGATTA_UNATTENDED -u CLAUDE_UNATTENDED -u CI -u GITHUB_ACTIONS -u CIRCLECI sh "$I" "$@" > "$T/out" 2>&1; echo $?; }
check "$(linst --schedule) $([ -e "$PL" ] && echo written || echo none)" "0 written" "--schedule on Linux: the plist, loaded by systemd-launchctl"
has "$T/sdunits/dev.regatta.helloworld-nightly.timer" "OnCalendar=*-*-* 03:30:00" "  a user timer at 03:30"
has "$T/sdunits/dev.regatta.helloworld-nightly.timer" "Persistent=true" "  a night missed while the node was down runs at its boot"
has "$T/sdunits/dev.regatta.helloworld-nightly.service" '"nightly"' "  its service the nightly"
has "$T/sd.log" "enable --now dev.regatta.helloworld-nightly.timer" "  enabled and started"
check "$(linst --remove) $(ls "$T/sdunits" "$T/la" | grep -c nightly) $([ -e "$T/lc.log" ] && echo called || echo untouched)" "0 0 untouched" "  --remove: unit and plist gone, launchctl never called"
check "$(python3 -c '
import importlib.machinery as m, importlib.util as u, sys
sp = u.spec_from_loader("helloworld", m.SourceFileLoader("helloworld", sys.argv[1]))
mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
print(mod.masked("at Alphabet Soupkitchen, mail maker@example.org", mod.words_regex(["Alphabet Soup", "Soupkitchen"])))' "$B/helloworld")" \
      "at Al…, mail ma…" "the logbook's mask: overlapping words cut as one, an address too"
rm -r "$T/config/helloworld"

echo "a repo's own words: .helloworld/words, beside the shared list (a house repo's open-source design, S2)"
# A third scratch pair, its public main made by hand with the private tree's files (the replay's base).
# The planted words are made up, one long and one in a key's shape; neither is on the shared list.
RW="$T/rw"; PUBW="$T/rw-public.git"
git init -q --bare -b main "$T/rw-origin.git"; git init -q --bare -b main "$PUBW"
git init -q -b main "$RW"; git -C "$RW" config user.name "Film Maker"; git -C "$RW" config user.email maker@example.org
git -C "$RW" config commit.gpgsign false; git -C "$RW" remote add origin "$T/rw-origin.git"
mkdir -p "$RW/.helloworld"; printf '# Rig\n' > "$RW/README.md"; printf 'print(1)\n' > "$RW/rig.py"
printf 'README.md\nrig.py\n' > "$RW/.helloworld/allowlist.txt"; echo "$PUBW" > "$RW/.helloworld/remote"
rcw() { git -C "$RW" add -A; git -C "$RW" commit -q -m "$1" ${2:+-m "$2"}; }
rcw "Docs: the first README"; git -C "$RW" push -q origin main
chkw() { env -u CLAUDECODE python3 "$B/helloworld" check "$RW" "$@" > "$T/out" 2>&1; echo $?; }
check "$(chkw)" 0 "a repo whose history never held .helloworld/words: checked as before"
lacks "$T/out" ".helloworld/words" "  and the file is not named"
git clone -q "$PUBW" "$T/rw-gh" 2>/dev/null; git -C "$T/rw-gh" config user.name "Film Maker"; git -C "$T/rw-gh" config user.email maker@example.org
cp "$RW/README.md" "$RW/rig.py" "$T/rw-gh/"; git -C "$T/rw-gh" add -A; git -C "$T/rw-gh" commit -qm "Docs: the first README"
git -C "$T/rw-gh" push -q origin main
printf '%s\n' "# the rig's own" gadgetry "zib_lamp  # the lamp's key" > "$RW/.helloworld/words"; rcw "Rig: its own words"
git -C "$RW" push -q origin main
check "$(chkw)" 0 "with the file: a clean tree passes"
has "$T/out" ".helloworld/words (2 words, from origin/main)" "  the file named and counted, its words never printed"
has "$T/out" "word list $T/words.txt ($(grep -cv '^#' "$T/words.txt") words" "  the shared list counted alone"
brw() { git -C "$RW" checkout -q -B "$1" main; }
brw rw-tree; printf "print('GADGETRY')\nprint('Zib_Lamp')\n" >> "$RW/rig.py"; rcw "Rig: prints"; git -C "$RW" checkout -q main
check "$(chkw --ref rw-tree)" 1 "a word of the file in a published file: refused"
has "$T/out" "rig.py:2: private word — GADGETRY" "  case-blind: GADGETRY for gadgetry"
has "$T/out" "rig.py:3: private word — Zib_Lamp" "  and Zib_Lamp for zib_lamp"
check "$(CLAUDECODE=1 python3 "$B/helloworld" check "$RW" --ref rw-tree > "$T/out" 2>&1; echo $?)" 1 "  inside an agent's shell"
lacks "$T/out" "GADGETRY" "  the repo's words print masked, as the shared list's"
brw rw-msg; printf 'print(2)\n' > "$RW/rig.py"; rcw "Rig: the gadgetry knob"
printf 'print(3)\n' > "$RW/rig.py"; rcw "Rig: prints three" "Tested with zib_lamp on."; git -C "$RW" checkout -q main
check "$(chkw --ref rw-msg)" 0 "words in commit messages: the tree is clean, check's exit is the tree's"
has "$T/out" "subject has a private word — gadgetry" "  the replay refuses the subject"
has "$T/out" "→ Rig: prints three [its body has findings: the subject goes alone]" "  and drops the body"
cmw() { env -u CLAUDECODE python3 "$B/helloworld" check-message "$@" > "$T/out" 2>&1; echo $?; }
check "$(cmw --range main..rw-msg --repo "$RW")" 1 "check-message --range: the file's words in a subject and a body"
has "$T/out" "subject: private word — gadgetry (the replay refuses this subject)" "  the subject"
has "$T/out" "body:1: private word — zib_lamp (the replay drops this body)" "  the body"
check "$(cmw --subject 'Rig: the Gadgetry knob' --repo "$RW")" 1 "check-message --subject --repo: the file's words too"
check "$(cmw --subject 'Rig: the Gadgetry knob')" 0 "  without --repo no repo is read: the shared list alone"
check "$(NOLIST env -u CLAUDECODE python3 "$B/helloworld" check-message --range main..rw-msg --repo "$RW" > "$T/out" 2>&1; echo $?)" 1 \
      "no shared list on the Mac: the file's words still refuse"
has "$T/out" "patterns only: no word list here, bar .helloworld/words" "  and the last line says so, in the words /finish reads"
lacks "$T/out" "the word-list part is skipped" "  the skip line names only the shared list"
brw rw-early; git -C "$RW" reset -q --hard main~1; printf 'print(4)\n' > "$RW/rig.py"; rcw "Rig: the gadgetry dial"
check "$(cmw --range main..rw-early --repo "$RW")" 1 "a branch forked before main had the file: the range's base gives its words"
has "$T/out" "subject: private word — gadgetry" "  the subject meets main's file"
git -C "$RW" checkout -q main
brw rw-gone; git -C "$RW" rm -q .helloworld/words; rcw "Rig: words gone"; git -C "$RW" checkout -q main
check "$(chkw --ref rw-gone)" 2 "the file deleted after the history held it: refused, a setup error"
has "$T/out" ".helloworld/words is missing at $(git -C "$RW" rev-parse --short=7 rw-gone)" "  naming the file"
has "$T/out" "this repo's history had it" "  and why it is owed"
git -C "$RW" checkout -q rw-gone
check "$(cmw --range main..rw-gone --repo "$RW")" 2 "  check-message --range at a HEAD without it refuses too"
has "$T/out" ".helloworld/words is missing at" "  naming the file"
mkdir -p "$RW/sub"
check "$(cmw --range main..rw-gone --repo "$RW/sub")" 2 "  and from a subfolder of the checkout"
check "$(cmw --subject 'Rig: x' --repo "$RW/sub")" 2 "  one message with --repo a subfolder: the same refusal"
git -C "$RW" checkout -q main
brw rw-ours; git -C "$RW" reset -q --hard main~1; git -C "$RW" merge -q -s ours main -m "Merge main, keeping ours"
printf "print('gadgetry')\n" >> "$RW/rig.py"; rcw "Rig: after the merge"; git -C "$RW" checkout -q main
check "$(chkw --ref rw-ours)" 2 "the file dropped by a merge that kept the side without it: refused"
has "$T/out" ".helloworld/words is missing at" "  naming the file"
git clone -q --depth 1 --branch rw-gone "file://$RW" "$T/rw-shallow" 2>/dev/null
check "$(env -u CLAUDECODE python3 "$B/helloworld" check "$T/rw-shallow" --ref HEAD > "$T/out" 2>&1; echo $?)" 2 \
      "a shallow clone without the file: refused, it cannot read the history"
has "$T/out" "a shallow clone cannot tell" "  and says why"
brw rw-empty; printf '# none yet\n\n' > "$RW/.helloworld/words"; rcw "Rig: words emptied"; git -C "$RW" checkout -q main
check "$(chkw --ref rw-empty)" 2 "the file with no entry: refused"
has "$T/out" "the private word list .helloworld/words is empty" "  naming the file"
brw rw-hash; printf 'gad#getry\n' > "$RW/.helloworld/words"; rcw "Rig: a hash"; git -C "$RW" checkout -q main
check "$(chkw --ref rw-hash)" 2 "an entry with '#' inside: refused, as the shared list's"
check "$(GIT_LITERAL_PATHSPECS=1 chkw --ref rw-gone)" 2 "  GIT_LITERAL_PATHSPECS=1 in the caller's shell: the deletion still refused"
for b in rw-gone rw-empty; do
  git -C "$RW" checkout -q -B "$b-fix" "$b"; git -C "$RW" show main:.helloworld/words > "$RW/.helloworld/words"; rcw "Rig: words back"
  check "$(cmw --range "$b..HEAD" --repo "$RW")" 0 "a branch restoring the file over a base without it ($b): the base never refuses"
  has "$T/out" "note: the range's base adds no words" "  said in one line"
done
git -C "$RW" checkout -q main
git -C "$RW" push -q -f origin rw-gone:main
check "$(env -u CLAUDECODE python3 "$B/helloworld" publish --pr "$RW" > "$T/out" 2>&1; echo $?)" 2 "publish --pr at a main without the file: refused before anything is pushed"
has "$T/out" ".helloworld/words is missing at" "  naming the file"
check "$(git -C "$PUBW" for-each-ref | grep -c publish)" 0 "  no branch on the public repo"
brw rw-night; git -C "$RW" rm -q .helloworld/words; printf 'mode: pr\n' > "$RW/.helloworld/nightly"; rcw "Rig: nightly, words gone"
git -C "$RW" checkout -q main; git -C "$RW" push -q -f origin rw-night:main
check "$(night --dry-run "$RW")" 1 "the nightly at a main without the file: held"
has "$T/out" "held: its own word list: .helloworld/words is missing at" "  naming the file"
git -C "$RW" push -q -f origin main:main
git -C "$T/rw-gh" tag -a v1 -m "The zib_lamp build"; git -C "$T/rw-gh" push -q origin v1
check "$(chkw)" 1 "the public history: a tag's message with a word of the file, refused"
has "$T/out" "tag message:1: private word — zib_lamp" "  the history scan reads the file's words"

# git's stdin is a temporary file, never `input=`: communicate()'s pipe hung a cat-file --batch for
# hours on macOS 12 (2026-10-27). Structural, so a revert fails on every Mac, not only the one that hung.
stdinunit() { python3 -c '
import importlib.machinery as m, importlib.util as u, os, sys
sp = u.spec_from_loader("helloworld", m.SourceFileLoader("helloworld", sys.argv[1]))
mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
seen, real = [], mod.subprocess.run
def run(*a, **k):
    seen.append(("input" in k, k.get("stdin") is None or hasattr(k.get("stdin"), "fileno")))
    return real(*a, **k)
mod.subprocess.run = run
repo = sys.argv[2]
ids = mod.git(repo, "rev-list", "--objects", "--all").stdout.split()[::2][:2000]
out = mod.git_bytes(repo, "cat-file", "--batch-check", input="\n".join(ids) + "\n")
h = mod.git(repo, "hash-object", "--stdin", input="hi\n").stdout.strip()
print(len(out.splitlines()) == len(ids), h == "45b983be36b73c0788dc9cbcb76cbb80fc7bb057",
      all(not i and s for i, s in seen))
mod.tempfile.tempdir = sys.argv[3]
try:
    mod.git(repo, "hash-object", "--stdin", input="hi\n"); print("no refusal")
except mod.Refused as e:
    print("refused" if "temporary file" in str(e) else e)' "$B/helloworld" "$R" "$T/no-such-tmp"; }
check "$(stdinunit | head -1)" "True True True" "git's input goes as a file, never input=: a batch, a str, no call with input"
check "$(stdinunit | tail -1)" "refused" "  a temp dir that is gone: Refused (exit 2), not a traceback"

echo "check --base: a branch's check scans only the published files it adds or changes (2026-12-14)"
# main holds a finding already (a word added to the list since it landed): only the whole tree meets it.
D="$T/delta"; git init -q -b main "$D"
git -C "$D" config user.name "Film Maker"; git -C "$D" config user.email maker@example.org; git -C "$D" config commit.gpgsign false
mkdir -p "$D/.helloworld" "$D/docs"
printf 'Harbourview, the old line\n' > "$D/old.md"; printf 'clean\n' > "$D/a.md"
printf 'Harbourview, kept private\n' > "$D/docs/later.md"
printf 'people:\n  - {name: "Zed Quill"}\n' > "$D/CREDITS.yaml"
printf 'a.md\nold.md\nCREDITS.yaml\n' > "$D/.helloworld/allowlist.txt"; echo "$PUB" > "$D/.helloworld/remote"
git -C "$D" add -A; git -C "$D" commit -qm base
dchk() { env -u CLAUDECODE python3 "$B/helloworld" check "$D" --ref "$1" --base main > "$T/out" 2>&1; echo $?; }
# dbranch <name> <file> <line>: main plus one line appended to <file>, nothing else
dbranch() {
  git -C "$D" checkout -q -B "$1" main; printf '%s\n' "$3" >> "$D/$2"
  git -C "$D" add -A; git -C "$D" commit -qm "$1"; git -C "$D" checkout -q main
}
check "$(env -u CLAUDECODE python3 "$B/helloworld" check "$D" --ref main > "$T/out" 2>&1; echo $?)" 1 "the whole tree: main's own finding is met"
dbranch docs docs/notes.md "Harbourview, in an unpublished file"
check "$(dchk docs)" 0 "a change to unpublished files alone: clean, main's old finding not met"
has "$T/out" "delta: 0 of 3 published files added or changed since main" "  says how many it scanned"
lacks "$T/out" "old.md" "  old.md, unchanged, is not scanned"
dbranch pubok a.md "a plain new line"
check "$(dchk pubok)" 0 "a clean change to a published file passes"
has "$T/out" "delta: 1 of 3" "  that one file scanned"
dbranch pubbad a.md "on MyLaptop"
check "$(dchk pubbad)" 1 "a private word in a changed published file: refused"
has "$T/out" "a.md" "  named in its file"
lacks "$T/out" "old.md" "  and main's old finding still not met"
dbranch credited a.md "With Zed Quill."
check "$(dchk credited)" 0 "CREDITS.yaml rides along: a credited name in a changed file passes"
dbranch newly .helloworld/allowlist.txt "docs/later.md"
check "$(dchk newly)" 1 "a file newly allowlisted goes public for the first time: scanned, refused"
has "$T/out" "docs/later.md" "  named"
dbranch words .helloworld/words "Quokka"
check "$(dchk words)" 1 "the repo's words changed: the whole tree is scanned (main's finding met)"
has "$T/out" "delta: .helloworld/words changed: the whole tree is scanned" "  and says why"
dbranch exempt .helloworld/exemptions.txt "old.md:Harbourview"
check "$(dchk exempt)" 0 "the exemptions changed: the whole tree, which the new exemption clears"
has "$T/out" "delta: .helloworld/exemptions.txt changed" "  says why"
dbranch credits CREDITS.yaml "  - {name: \"Ana Bell\"}"
check "$(dchk credits)" 1 "CREDITS.yaml changed: the whole tree is scanned"
has "$T/out" "delta: CREDITS.yaml changed" "  says why"
check "$(env -u CLAUDECODE python3 "$B/helloworld" check "$D" --ref docs --base nosuch > "$T/out" 2>&1; echo $?)" 1 \
  "a base that is not here: the whole tree, never a pass by default"
has "$T/out" "delta: no commit nosuch here: the whole tree is scanned" "  says why"
lacks "$T/out" "pending:" "  and no dry replay, even scanning the whole tree"
git -C "$D" checkout -q -B uncredit main; grep -vxF CREDITS.yaml "$D/.helloworld/allowlist.txt" > "$T/al"
cp "$T/al" "$D/.helloworld/allowlist.txt"; git -C "$D" commit -qam uncredit; git -C "$D" checkout -q main
check "$(dchk uncredit)" 1 "CREDITS.yaml taken off the allowlist: consent withdrawn, the whole tree is scanned"
has "$T/out" "delta: CREDITS.yaml changed" "  says why"
git -C "$D" checkout -q -B nocredits main; cp "$T/al" "$D/.helloworld/allowlist.txt"; git -C "$D" rm -q CREDITS.yaml
git -C "$D" commit -qam nocredits; git -C "$D" checkout -q main
check "$(dchk nocredits)" 1 "CREDITS.yaml deleted: the whole tree too"
git -C "$D" checkout -q -B orphan main; printf 'old.md:Harbourview\n' > "$D/.helloworld/exemptions.txt"
git -C "$D" add -A; git -C "$D" commit -qm ex
git -C "$D" checkout -q -B orphan2 orphan; grep -vxF old.md "$D/.helloworld/allowlist.txt" > "$T/al"
cp "$T/al" "$D/.helloworld/allowlist.txt"; git -C "$D" commit -qam unpublish; git -C "$D" checkout -q main
check "$(env -u CLAUDECODE python3 "$B/helloworld" check "$D" --ref orphan2 --base orphan > "$T/out" 2>&1; echo $?)" 1 \
  "an exemption left for a file no longer published: judged, refused as the whole tree refuses it"
has "$T/out" "old.md is not published" "  named"
dbranch moved a.md "the branch's line"
git -C "$D" checkout -q -B mainnext main; printf 'on MyLaptop\n' >> "$D/old.md"; git -C "$D" commit -qam next; git -C "$D" checkout -q main
check "$(env -u CLAUDECODE python3 "$B/helloworld" check "$D" --ref moved --base mainnext > "$T/out" 2>&1; echo $?)" 0 \
  "the base moved on after the fork: only the branch's own change counts, from the merge base"
has "$T/out" "delta: 1 of 3" "  one file, not the base's newer old.md"
# the contract's own line, `check . --ref HEAD`: a branch judged against origin/main, main itself whole
git -C "$D" update-ref refs/remotes/origin/main main
hchk() { (cd "$D" && git checkout -q "$1" && env -u CLAUDECODE python3 "$B/helloworld" check . --ref HEAD ${2:-} > "$T/out" 2>&1; echo $?; git checkout -q main); }
check "$(hchk docs)" 0 "--ref HEAD on a branch: its change alone, against origin/main"
has "$T/out" "delta: 0 of 3 published files added or changed since origin/main" "  says so"
check "$(hchk main)" 1 "--ref HEAD on main itself: nothing to narrow by, the whole tree (main's finding met)"
has "$T/out" "delta: HEAD adds nothing to origin/main: the whole tree is scanned, with no dry replay" "  says why"
check "$(hchk docs --whole)" 1 "--whole: the whole tree, as before"
lacks "$T/out" "delta:" "  no delta line"
check "$(env -u CLAUDECODE python3 "$B/helloworld" check "$D" --ref docs > "$T/out" 2>&1; echo $?)" 1 \
  "any other --ref with no --base: the whole tree, as before"
check "$(env -u CLAUDECODE python3 "$B/helloworld" check "$D" --ref docs --base main --whole > "$T/out" 2>&1; echo $?)" 1 \
  "--whole wins over --base"
dbranch badmsg .helloworld/messages "notasha a subject"
check "$(dchk badmsg)" 2 "a malformed messages line: refused as the replay refuses it"
dbranch msgword .helloworld/messages "abcdef1 Fixed on MyLaptop"
check "$(dchk msgword)" 1 "a reviewed subject the branch adds meets the scan: it goes public as a commit subject"
has "$T/out" ".helloworld/messages abcdef1" "  named"
mkdir -p "$D/modules/helloworld/bin"; printf 'gate\n' > "$D/modules/helloworld/bin/helloworld"
git -C "$D" add -A; git -C "$D" commit -qm "the gate's own file"; git -C "$D" update-ref refs/remotes/origin/main main
dbranch selfgate modules/helloworld/bin/helloworld "a wider pattern"
check "$(dchk selfgate)" 1 "the gate's own code changed: the whole tree is scanned (main's finding met)"
has "$T/out" "delta: the gate's own code (modules/helloworld/bin/helloworld) changed" "  says why"
cp "$HELLOWORLD_WORDLIST" "$T/words-later.txt"
python3 -c 'import os, sys, time; os.utime(sys.argv[1], (time.time() + 3600,) * 2)' "$T/words-later.txt"
check "$(HELLOWORLD_WORDLIST="$T/words-later.txt" dchk docs)" 1 "the shared word list changed since the fork: the whole tree (main's finding met)"
has "$T/out" "delta: the shared word list changed since the branch forked" "  says why"
dbranch ident .helloworld/identities "someone-else@example.org"
check "$(dchk ident)" 1 "identities changed: the public history is scanned against the new list"
has "$T/out" "history" "  its findings"

echo
[ $fails -eq 0 ] && echo "all passed" || { echo "$fails FAILED"; exit 1; }
