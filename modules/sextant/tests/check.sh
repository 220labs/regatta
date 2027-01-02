#!/usr/bin/env bash
# sextant's check: Sparks' suite (scratch dirs, stub whisper and claude, a fake GitHub remote and a
# fake TypeSafe server; no network, no model), the redaction bench's --help (it loads the core
# through common.tool(), G37), the launcher template compiled once with its two defines, and
# install.sh's syntax. The suite needs macOS (`say`, `afconvert`): elsewhere it is skipped with one
# printed line and the rest still runs (the design's C5: a macOS-only check stays in /finish on a Mac; off one,
# the pull request's macOS check). The
# sounding queue's suite (tests/soundings.sh) and the weekly job's (tests/schedule.sh: install.sh's
# plist with and without aurora, the module's own runner) run everywhere, and so do pitch's
# (tests/pitch.sh: the renders' checker and builder against their fixtures) and the North Star's
# (tests/north_star.sh: init, show and check against scratch config dirs), and the bound on Sparks' suite's `say` and
# `afconvert` (tests/say_hang.sh, on a stand-in that never returns).
# `sparks --help` prints its usage and an unknown argument exits 2 before anything runs (both
# checked below); a bare `sparks` is still a live pass on the Mac's own config.
# The navigator's suite (tests/navigate.sh, coding-scope S5: fake recogniser, model, calendar and CLI) needs macOS too.
#   bash modules/sextant/tests/check.sh            SPARKS_SUITE=0 skips Sparks' suite (about 6 min), NAVIGATE_SUITE=0 navigate's
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "sextant's check" "$0" ${1+"$@"} || exit 2
# One day for the whole suite: its cases read the day once and a tool names a log or a note by it later. A fixed zone in
# which it is now 12:xx keeps midnight out between them: the same line as aurora's, whose tests/midnight.sh tests it there.
# A fixture that clears the environment carries TZ through, or its process falls back to the host's zone.
TZ="MIDDAY$(printf '%+d' $((10#$(date -u +%H) - 12)))"; export TZ
D="$(cd "$(dirname "$0")/.." && pwd)"
nav=   # navigate's suite, run beside the rest: stopped with this one (a background job ignores Ctrl-C by itself)
T=$(mktemp -d); trap '[ -z "$nav" ] || kill "$nav" 2>/dev/null; rm -rf "$T"' EXIT
rc=0
echo "== sparks"
if [ "${SPARKS_SUITE:-1}" = 0 ]; then echo "  skipped: SPARKS_SUITE=0"
elif [ "$(uname)" = Darwin ]; then bash "$D/tests/sparks.sh" || rc=1
else echo "  skipped: the suite needs macOS (say, afconvert), not run on this host (a macOS run of this line covers it; where a pull request's check runs on a Mac, pr merge waits for it)"; fi
echo "== navigate"
if [ ! -f "$D/tests/navigate.sh" ]; then echo "  skipped: this copy holds no navigate"
elif [ "${NAVIGATE_SUITE:-1}" = 0 ]; then echo "  skipped: NAVIGATE_SUITE=0"
elif [ "$(uname)" = Darwin ]; then bash "$D/tests/navigate.sh" > "$T/navigate.log" 2>&1 & nav=$!   # beside the rest, its log read at the end
else echo "  skipped: the suite needs macOS (afconvert, launchctl), not run on this host (a macOS run of this line covers it; where a pull request's check runs on a Mac, pr merge waits for it)"; fi
echo "== the rest"
bash "$D/tests/say_hang.sh" || rc=1
python3 "$D/tests/redactions.py" || rc=1
python3 "$D/tests/intake.py" || rc=1
python3 "$D/tests/startword.py" || rc=1
python3 "$D/tests/propose.py" || rc=1
python3 "$D/tests/recsource.py" || rc=1
python3 "$D/tests/recordings.py" || rc=1
python3 "$D/tests/rectranscribe.py" || rc=1
python3 "$D/tests/promise_cases.py" || rc=1
python3 "$D/tests/recledger.py" || rc=1
ok() { if [ "$1" = 0 ]; then echo "  ok   $2"; else echo "  FAIL $2"; rc=1; fi; }
grep -q 'the step rule' "$D/agents/sounder.md" && ! grep -q 'the block rule' "$D/agents/sounder.md"
ok $? "the shared sounder instructions name blueprint units steps"
python3 "$D/bench/redaction/run.py" --help >/dev/null; ok $? "bench/redaction/run.py --help finds the core"
python3 - "$D/bench/redaction/run.py" "$T" <<'PY' >/dev/null
import json, os, subprocess, sys
p, tmp = os.path.abspath(sys.argv[1]), sys.argv[2]
sys.path.insert(0, os.path.dirname(p))
import run as m
assert m.SOURCE == p and m._script_path("/a/b/../c.py") == "/a/b/../c.py" and m._script_path("~unlisted/run.py") == os.path.join(os.getcwd(), "~unlisted/run.py")
seen = []
class Stub:
    def ask(self, state, qs, model=None, source=None, caller=None, prior=None):
        seen.append((source, prior, p in json.dumps({"s": state, "q": qs})))
        return {"answers": {k: {"noul": 0.1, "choice": "none"} for k in qs}, "cost_usd": 0.0, "ms": 1, "model": "jev-1.14.0"}
t = {"id": "t1", "sentences": [{"text": "a plain idea."}]}
for fn in (m.jev_sent, m.jev_memo, m.jev_short): list(fn(t, Stub(), "jev-latest"))
assert seen == [(p, "bench", False)] * 3, seen
cfg, proj, unreg, ext_wt = os.path.join(tmp, "r18cfg"), os.path.join(tmp, "r18p"), os.path.join(tmp, "r18unreg"), os.path.join(tmp, "r18extwt")
open_repo = os.path.join(proj, "open")
for d in (os.path.join(cfg, "regatta"), os.path.join(cfg, "wharf"), open_repo, unreg): os.makedirs(d, exist_ok=True)
for d in (open_repo, unreg):
    subprocess.run(["git", "init", "-q", d], check=True, timeout=15); open(os.path.join(d, "run.py"), "w").write("# stub\n")
subprocess.run(["git", "-C", open_repo, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A"], check=True, timeout=15)
subprocess.run(["git", "-C", open_repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], check=True, timeout=15)
subprocess.run(["git", "-C", open_repo, "worktree", "add", "-q", ext_wt, "-b", "ext-wt"], check=True, timeout=15)
open(os.path.join(cfg, "regatta", "projects"), "w").write(proj + "\n")
open(os.path.join(cfg, "regatta", "guarded"), "w").write("bench\n")
open(os.path.join(cfg, "wharf", "repos.json"), "w").write(json.dumps({"repos": {"open": {}}}))
acct, cbin, picks, cenvs, pdir = (os.path.join(tmp, x) for x in ("r18-acct", "r18-claude", "r18-picks", "r18-cenv", "r18-pdir"))
os.makedirs(pdir, exist_ok=True)
open(acct, "w").write("#!/usr/bin/env python3\nimport json,os,sys\nr=sys.argv[sys.argv.index('--repo')+1]\nif not os.path.isdir(r): sys.exit(2)\nopen(os.environ['R18_P'],'a').write(json.dumps(sys.argv[1:])+'\\n')\nprint(json.dumps({'account':'acct-open','env':{'CLAUDE_CONFIG_DIR':os.environ['R18_D']}}))\n")
open(cbin, "w").write("#!/usr/bin/env python3\nimport json,os,re,sys\ntxt=sys.stdin.read()\nopen(os.environ['R18_E'],'a').write(json.dumps({'dir':os.environ.get('CLAUDE_CONFIG_DIR'),'txt':txt})+'\\n')\nprint(json.dumps({'structured_output':{i:'no' for i in re.findall(r'^(s\\d+):',txt,re.M)},'total_cost_usd':0.01}))\n")
os.chmod(acct, 0o755); os.chmod(cbin, 0o755)
env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN") and not k.startswith("GATE_")}
env.update(REGATTA_CONFIG=cfg, CLAUDE_REPOS_JSON=os.path.join(cfg, "wharf", "repos.json"), GATE_ACCOUNT=acct, CLAUDE_BIN=cbin,
           GATE_LOG=os.path.join(tmp, "r18-gate.jsonl"), JEV_LOG=os.path.join(tmp, "r18-jev.jsonl"), TYPESAFE_API_KEY="sk-test", R18_P=picks, R18_E=cenvs, R18_D=pdir)
probe = ("import os, sys; sys.path.insert(0, os.path.dirname(sys.argv[1])); import run as m\n"
         "t={'id':'t1','sentences':[{'text':'a plain idea.'}]}; jev=m.client(); sent=[]; m.SOURCE=sys.argv[2]\n"
         "jev._request=lambda *a:(sent.append(a),({'model':'jev-1.14.0','usage':{'input_tokens':5},'answers':{'sensitive':{'noul':0.1},'category':{'choice':'none'},'s1':{'noul':0.1}}},'r1',1))[1]\n"
         "for fn in (m.jev_sent,m.jev_memo,m.jev_short):\n"
         "    try: list(fn(t,jev,'jev-latest')); assert False\n"
         "    except jev.JevError as e: assert e.refused and e.refused.by_prior and sys.argv[2] not in str(e)\n"
         "try: list(m.gate_claude(t)); assert False\n"
         "except Exception as e: assert getattr(e,'refused',None) and e.refused.by_prior and sys.argv[2] not in str(e)\n"
         "assert not sent\n")
subprocess.run([sys.executable, "-c", probe, p, os.path.join(open_repo, "run.py")], env=env, check=True, timeout=30)
assert not os.path.exists(picks) and not os.path.exists(cenvs)
open(os.path.join(cfg, "regatta", "guarded"), "w").write("other-guard\n")
probe2 = "import os,sys; sys.path.insert(0,os.path.dirname(sys.argv[1])); import run as m; m.SOURCE=sys.argv[2]; assert len(list(m.gate_claude({'id':'t1','sentences':[{'text':'a plain idea.'}]})))==1"
for src_p in (os.path.join(open_repo, "run.py"), os.path.join(ext_wt, "run.py")):
    subprocess.run([sys.executable, "-c", probe2, p, src_p], env=env, check=True, timeout=30)
    p1, e1 = [json.loads(l) for l in open(picks)], [json.loads(l) for l in open(cenvs)]
    assert len(p1) == 1 and os.path.realpath(p1[0][p1[0].index("--repo") + 1]) == os.path.realpath(open_repo) and len(e1) == 1 and e1[0]["dir"] == pdir and open_repo not in e1[0]["txt"]
    os.unlink(picks); os.unlink(cenvs)
subprocess.run([sys.executable, "-c", probe2, p, os.path.join(unreg, "run.py")], env=env, check=True, timeout=30)
e2 = [json.loads(l) for l in open(cenvs)]
assert not os.path.exists(picks) and len(e2) == 1 and e2[0]["dir"] is None and unreg not in e2[0]["txt"]
PY
ok $? "S18: bench/redaction/run.py passes script path + bench prior across all arms and routes registered Claude runs"
python3 -c "import ast, sys; [ast.parse(open(f).read(), f) for f in sys.argv[1:]]" "$D/bin/sparks" "$D/bin/redactions" "$D/lib/startword.py" "$D/lib/chainlib.py" "$D/lib/recsource.py" "$D/lib/recordingslib.py" "$D/lib/reccutlib.py" "$D/lib/reclivelib.py" "$D/lib/rectranscribelib.py" "$D/lib/recledgerlib.py"; ok $? "bin/sparks, bin/redactions, lib/startword.py, lib/chainlib.py, lib/recsource.py and the recordings libs parse"
python3 "$D/bin/sparks" --help | grep -q 'sparks --route'; ok $? "sparks --help prints its usage"
python3 "$D/bin/sparks" --bogus >/dev/null 2>&1; [ $? = 2 ]; ok $? "sparks refuses an unknown argument, running nothing"
# the employer-org filter: only the knowledge repo's GitHub owner routes; with none, no GitHub repo does
mkdir -p "$T/p/mine/.git" "$T/p/work/.git" "$T/p/local/.git" "$T/p/vault/.git"
echo '{"repos": {"vault": {"knowledge": true, "github": "me/vault"}, "mine": {"github": "me/mine"}, "work": {"github": "corp/work"}, "local": {}}}' >"$T/r1.json"
echo '{"repos": {"mine": {"github": "me/mine"}, "local": {}}}' >"$T/r2.json"
cands() { SPARKS_CONFIG="$T/none.json" SPARKS_REPOS="$T/$1" SPARKS_PROJECTS="$T/p" python3 -c "
import sys; from importlib.machinery import SourceFileLoader; sys.argv = ['sparks']
print(' '.join(sorted(SourceFileLoader('sparks', '$D/bin/sparks').load_module().candidates())))"; }
[ "$(cands r1.json)" = "local mine vault" ]; ok $? "routing skips another owner's repo"
[ "$(cands r2.json)" = "local" ]; ok $? "  and every GitHub repo when no knowledge repo names an owner"
# `redactions audit` and `trial` reach the classifier through classify_sentences(), not gate_ready():
# it refuses on its own, before any request, without sextant/source or the vendor's quote
C="$T/c"; mkdir -p "$C/regatta" "$T/proj" "$T/logs"; touch "$C/regatta/overlay"
echo me >"$C/regatta/owner"; echo _vault >"$C/regatta/guarded"; echo none >"$C/regatta/orca-deny"
echo "$T/logs" >"$C/regatta/log-dir"; echo "$T/proj" >"$C/regatta/projects"
echo '{"sites": {"sparks.redact": {"kind": "classify", "provider": "jev", "when_off": "fail"}}}' >"$C/regatta/models.json"
echo '{"redact_approved": {"typesafe": "ok"}}' >"$T/quoted.json"; echo '{}' >"$T/unquoted.json"
classify() { REGATTA_CONFIG="$C" SPARKS_CONFIG="$T/$1" TYPESAFE_BASE_URL=http://127.0.0.1:9 TYPESAFE_API_KEY=x python3 -c "
import sys; from importlib.machinery import SourceFileLoader; sys.argv = ['sparks']
m = SourceFileLoader('sparks', '$D/bin/sparks').load_module()
try: m.classify_sentences({'a': 'hello there.'}); print('sent')
except m.gate.GateError as e: print(e)" 2>&1; }
classify quoted.json | grep -q 'sextant/source is missing'; ok $? "redaction refuses without sextant/source"
echo _vault >"$C/sextant-source.tmp"; mkdir -p "$C/sextant"; mv "$C/sextant-source.tmp" "$C/sextant/source"
classify unquoted.json | grep -q 'redact_approved has no'; ok $? "  and without the vendor's quote"
[ -z "$(ls -A "$T/logs")" ]; ok $? "  having sent nothing"
# launcher.c.in is macOS-only (setiopolicy_np): CI's ubuntu has a cc too (review, 2026-10-19)
if [ "$(uname)" = Darwin ] && command -v cc >/dev/null 2>&1; then
  cc -O2 -Wall -Werror -x c -DSPARKS_SCRIPT='"/x/sparks"' -DSPARKS_CONFIG_PATH='"/x/c.json"' -o "$T/l" "$D/launcher.c.in" 2>"$T/cc.err"
  ok $? "launcher.c.in compiles with its two defines"
  ! cc -x c -o "$T/l2" "$D/launcher.c.in" 2>/dev/null; ok $? "  and refuses to without them"
elif [ "$(uname)" = Darwin ]; then echo "  skipped: no cc"
else echo "  skipped: launcher.c.in is macOS-only, not run on this host (a macOS run of this line covers it; where a pull request's check runs on a Mac, pr merge waits for it)"; fi
# /sounding (the Sounding's S4): its frontmatter, and every `keel <verb> … --flag` it tells a session
# to run is one keel takes — a renamed flag would otherwise fail only when a sounding reaches it.
# keel is a peer (its own module): absent, as in an install of sextant alone, those cases are skipped.
SK="$D/skills/sounding/SKILL.md"
# Without PyYAML, a text check; with it, a description that does not parse fails (no fallback then).
python3 -c '
import sys
t = open(sys.argv[1]).read()
try: import yaml
except ImportError: sys.exit(0 if t.startswith("---\nname: sounding\ndescription: ") else 1)
m = yaml.safe_load(t.split("---")[1]); sys.exit(0 if m["name"] == "sounding" and m["description"] else 1)' "$SK"
ok $? "skills/sounding: its frontmatter names it and says what it does"
for h in architect sr-architect sounder; do grep -q "| \`$h\` |" "$SK"; ok $? "  …and picks \`$h\` by scope"; done
# check_scope.py reads paths (`modules/<peer>` and `$D/../<peer>/`), so a peer named any other way skips this
# suite on that peer's change. This comment is that path for the peers run by name (keep the spelling): modules/keel
# (these flags), modules/wharf-runs (soundings.sh's queue_holds.py, pickup, dispatch), modules/wharf (principal.sh's
# council receipt), modules/lighthouse (`account pick --repo --json`), modules/plumb (trimlib, usage-report's config reader) and modules/meet-rig (tests/recsource.py); wharf-runs' test_check.sh holds a case per peer.
KEEL=$(python3 "$D/../regatta/bin/regatta" which keel 2>/dev/null) || KEEL=""   # through the core, as wharf's test_agents.sh
if [ -n "$KEEL" ]; then
  for v in lint line light yolo pull; do python3 "$KEEL" "$v" --help >/dev/null 2>&1; ok $? "  keel $v, which it runs, is a keel verb"; done
  lh=$(python3 "$KEEL" light --help 2>&1 | sed '/^positional/,$d')   # the usage block alone: other flags' help names these too
  for f in --check --plan --write --record --review --why; do printf '%s' "$lh" | grep -q -- "$f"; ok $? "  keel light $f, which it runs, is a flag"; done
  python3 "$KEEL" yolo --help 2>&1 | grep -q -- --dry-run; ok $? "  keel yolo --dry-run, which it runs, is a flag"
  python3 "$KEEL" lint --help 2>&1 | grep -q -- --strict; ok $? "  keel lint --strict, which it runs, is a flag"
else echo "  skipped: keel is not installed here (an install of sextant alone)"; fi
# /pitch and /captain (pitch-skill-wording, 2026-11-02): a description that parses (pitch's held an
# unquoted colon), and a linked skill runs bin/pitch by the module's real path, never `../../bin/pitch`
# from the link, which no allow rule on that path matches.
for s in pitch captain; do
  python3 -c '
import re, sys
t = open(sys.argv[1]).read()
try: import yaml
except ImportError:
    # No PyYAML: the text check. A single-quoted description doubles each inner apostrophe, a
    # double-quoted one closes, and a plain one is not empty and holds no ": " (the old pitch fault)
    # and no " #" (a comment).
    v = t.split("\n")[2][13:]
    ok = (re.fullmatch("\x27(?:[^\x27]|\x27\x27)+\x27", v) if v[:1] == "\x27"
          else re.fullmatch("\"(?:[^\"\\\\]|\\\\.)+\"", v) if v[:1] == "\""
          else v.strip() and ": " not in v and " #" not in v)
    sys.exit(0 if t.startswith("---\nname: " + sys.argv[2] + "\ndescription: ") and ok else 1)
try: m = yaml.safe_load(t.split("\n---\n")[0][4:])
except yaml.YAMLError as e: print(e, file=sys.stderr); sys.exit(1)
d = m.get("description") if isinstance(m, dict) else None
sys.exit(0 if isinstance(m, dict) and m.get("name") == sys.argv[2] and isinstance(d, str) and d.strip() else 1)' "$D/skills/$s/SKILL.md" "$s"
  ok $? "skills/$s: its frontmatter parses"
  ! grep -q '\.\./\.\./bin/pitch' "$D/skills/$s/SKILL.md"; ok $? "  …and never runs ../../bin/pitch from the link"
  grep -q 'realpath "<base directory>/\.\./\.\."' "$D/skills/$s/SKILL.md" && grep -q '^allowed-tools: .*Bash(realpath \*)' "$D/skills/$s/SKILL.md"
  ok $? "  …and resolves the module with realpath, which its allowed-tools name"
  # Both spellings the skill names, run on a link as a login dir holds it: each prints the module, not
  # the login dir (a plain `cd` drops `..` from the text before following the link, landing in the login dir).
  mkdir -p "$T/lk/$s/.claude/skills"; ln -s "$D/skills/$s" "$T/lk/$s/.claude/skills/$s"; B="$T/lk/$s/.claude/skills/$s"
  want=$(cd -P "$D" && pwd)
  grep -qF '(cd -P "<base directory>/../.." && pwd)' "$D/skills/$s/SKILL.md" && [ "$(cd -P "$B/../.." && pwd)" = "$want" ]
  ok $? "  …and its pre-macOS-13 fallback, run on a linked skill, prints the module"
  if command -v realpath >/dev/null; then
    rp=1; if [ "$(realpath "$B/../..")" = "$want" ] && [ -x "$want/bin/pitch" ]; then rp=0; fi
    ok "$rp" "  …and realpath, run on a linked skill, prints the module that holds bin/pitch"
  else echo "  skipped: realpath is not on this host (before macOS 13); the fallback case above stands"; fi
done
# /sounding --principal (the principal tier's S4): the council's road, bin/principal, against a council stand-in
# (any OS; the stubbed CLIs through the real council are wharf's test_council.sh), and the skill's section names
# its head by scope and every principal verb it runs, each one principal takes
bash "$D/tests/principal.sh" >"$T/principal.log" 2>&1; pr=$?; grep -E '^  FAIL|all passed|failed$|^skipped' "$T/principal.log"; [ "$pr" = 0 ] || tail -n 30 "$T/principal.log"
ok "$pr" "principal's suite (tests/principal.sh)"
grep -q '^## 6b\. `--principal`' "$SK" && grep -q '`principal-architect`' "$SK" && grep -q 'effort: "xhigh"' "$SK"
ok $? "skills/sounding: --principal picks principal-architect, or sounder at xhigh for a venture"
for v in run examine receipt check; do grep -q "<principal> $v --doc" "$SK" && python3 "$D/bin/principal" "$v" --help >/dev/null 2>&1; ok $? "  principal $v, which it runs, is a principal verb"; done
python3 "$D/bin/principal" run --help | grep -q -- '--approved' && python3 "$D/bin/principal" examine --help | grep -q -- '--research'; ok $? "  …and its flags are principal's"
# the preflight (principal-preflight, 2026-11-16): in section 6b, `principal run --check` comes before `principal run`
# and the head's spawn, its stop is spelt out, and the synthesis waits on an arm that answered
python3 - "$SK" <<'ORDER' >/dev/null
import sys
sec = open(sys.argv[1]).read().split("## 6b.", 1)[1].split("\n## ", 1)[0]
pre, run, spawn = sec.find("<principal> run --check --doc"), sec.find("<principal> run --doc"), sec.find("spawn the head on the draft")
assert 0 <= pre < run < spawn, (pre, run, spawn)
assert "**stop" in sec[pre:run] and "spawn no head" in sec[pre:run]
assert "relay the lines it prints" in sec[pre:run] and "ways forward it prints" in sec[pre:run]
session_way = sec[pre:run].split("a new session", 1)[1]
assert "from step 1" in session_way and "in that session" in session_way
assert "`answered: 0`" in sec and "spawn none unless the owner asks for one" in sec
# the hard stop (council-hardstop, 2026-12-05): dated, the owner quoted, its resume verbs named
assert "**The hard stop** (council-hardstop, 2026-12-05)" in sec and "never continue one if either component or step fails" in sec
assert "--redo <arm>" in sec and "--arms <arm>" in sec and "keep every asset" in sec
ORDER
ok $? "  the preflight stops before any spawn, relays its ways and restarts in a new session where needed; no synthesis on answered: 0; the hard stop"
python3 "$D/bin/principal" run --help | grep -q -- '--check'; ok $? "  …and --check is principal run's"
if [ -n "$KEEL" ]; then python3 "$KEEL" lint --help >/dev/null 2>&1 && grep -q '^PRINCIPAL_SINCE' "$KEEL"; ok $? "  keel's principal rule, which --strict runs, is there"; fi
# the sounding queue (the Sounding's S7): scratch dirs and git only, any OS
bash "$D/tests/soundings.sh" | tail -1; ok "${PIPESTATUS[0]}" "the sounding queue's suite (tests/soundings.sh)"
python3 "$D/bin/soundings" --help | grep -q 'soundings next'; ok $? "soundings --help prints its usage"
# the North Star (Evolve S4) and the portfolio (Evolve S6): scratch config and state dirs, any OS
bash "$D/tests/north_star.sh" >"$T/north_star.log" 2>&1; nr=$?; grep -E '^  FAIL|all passed|failed$' "$T/north_star.log"; ok "$nr" "the North Star's suite (tests/north_star.sh)"
python3 "$D/bin/sextant" north-star --help | grep -q 'check'; ok $? "sextant north-star --help prints its verbs"
bash "$D/tests/portfolio.sh" >"$T/portfolio.log" 2>&1; pr2=$?; grep -E '^  FAIL|all passed|failed$' "$T/portfolio.log"; [ "$pr2" = 0 ] || tail -n 30 "$T/portfolio.log"; ok "$pr2" "the portfolio's suite (tests/portfolio.sh)"
python3 "$D/bin/sextant" portfolio --help | grep -q 'candidates'; ok $? "sextant portfolio --help prints its flags"
# /sextant (B13): its frontmatter, and the weekly job and the module's own runner (G29), any OS
SX="$D/skills/sextant/SKILL.md"
head -3 "$SX" | grep -q '^name: sextant$' && grep -q '^disable-model-invocation: true$' "$SX"; ok $? "skills/sextant: named, and never invoked by the model"
grep -q 'libexec/sextant-run where' "$SX"; ok $? "  its paths come from sextant-run where"
t6=$(awk '/^6\. /{t=1} /^7\. /{t=0} t' "$SX")
case "$t6" in "6. **The North Star's goals**"*'`<north-star>`'*) r=0;; *) r=1;; esac; ok "$r" "  step 1's item 6: the North Star's goals, read from its file"
case "$t6" in *'by its `id` only where that is `g` and a number'*) r=0;; *) r=1;; esac; ok "$r" "  and an id in the owner's own words stays out of the layer"
case "$t6" in *'subject is itself personal'*'out of the layer: '*'DESIGN.md'*'`<ideas>/goals.md`'*) r=0;; *) r=1;; esac; ok "$r" "  and so does what it finds on a personal goal"
r=1; if ! grep -qiE 'side[ -]income' "$SX"; then r=0; fi; ok "$r" "  and no side income, in the description either"
grep -q '^8\. \*\*Models, prices, published evals\*\*' "$SX"; ok $? "  step 1's item 8: models, prices, evals (self-tuning S5)"
# its example tag line is what plumb's trim reads as intake (trimlib.sextant_lines), where plumb is installed
TL="$D/../plumb/lib/trimlib.py"
if [ -f "$TL" ]; then
  ex=$(grep -o '`- trim: builder — [^`]*`' "$SX" | tr -d '`'); printf '# entry\n%s\n' "$ex" > "$T/trim-entry.md"
  # public-deps: optional — `[ -f "$TL" ]` above is this very file, else the case prints its skip
  tr=1; if [ "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import trimlib; print(trimlib.sextant_lines([sys.argv[2]]))' "$(dirname "$TL")" "$T/trim-entry.md")" \
    = "['builder — cost per landed step — sonnet:high']" ]; then tr=0; fi; ok "$tr" "  its trim: tag line reads as trim's intake"
else echo "  skipped: plumb is not installed here (the trim: tag's reader)"; fi
python3 -c "import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])" "$D/libexec/sextant-run"; ok $? "libexec/sextant-run parses"
bash "$D/tests/schedule.sh" >"$T/schedule.log" 2>&1; sr=$?
grep -E '^  FAIL|all passed|FAILED$' "$T/schedule.log"; [ "$sr" = 0 ] || tail -n 30 "$T/schedule.log"
ok "$sr" "the weekly job's suite (tests/schedule.sh)"
# sparks login (any OS): account pick --repo against vault, caller env precedence, token home, fallbacks
mkdir -p "$T/lg-bin" "$T/lg-u" "$T/lg-cfg" "$T/lg-in" "$T/lg-vault/ideas" "$T/lg-arch" \
  "$T/lg-acct-tk" "$T/lg-acct-oa" "$T/lg-proj"
chmod 700 "$T/lg-acct-tk"
git init -q "$T/lg-vault"
cat > "$T/lg-models.json" <<'EOF'
{"defaults": {"claude": {"model": "opus"}}, "sites": {"sparks.shape": {"kind": "generate", "provider": "claude", "model": "haiku"}, "sparks.route": {"kind": "generate", "provider": "claude"}}}
EOF
printf 'broken json' > "$T/lg-torn.json"
python3 - "$T" <<'PY'
import hashlib, json, os, stat, sys
from pathlib import Path

t = Path(sys.argv[1])
tk = t / "lg-acct-tk"
vault = t / "lg-vault"
tok = "-".join(("fkl", "tkn", "s01", "qz9"))
tok_file = tk / ".oauth-token"
tok_file.write_text(tok + "\n", encoding="utf-8")
os.chmod(tok_file, stat.S_IRUSR | stat.S_IWUSR)
(t / "lg-tok-hash.txt").write_text(hashlib.sha256(tok.encode("utf-8")).hexdigest()[:12], encoding="utf-8")
(t / "lg-accts.json").write_text(json.dumps({"accounts": [{"label": "tkrow", "home": str(tk.resolve()), "token_secret": "S1"}]}), encoding="utf-8")
(t / "lg-repos.json").write_text(json.dumps({"repos": {"lg-vault": {"knowledge": True}}}), encoding="utf-8")
(t / "lg-vault-real.txt").write_text(str(vault.resolve()), encoding="utf-8")
(t / "lg-tk-real.txt").write_text(str(tk.resolve()), encoding="utf-8")
PY
cat > "$T/lg-bin/claude" <<'PY'
#!/usr/bin/env python3
import hashlib, json, os, sys
from pathlib import Path

out_dir = Path(os.environ["SPARKS_LG_CAP"])
tok_val = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN", "")
rec = {
    "config_dir": os.environ.get("CLAUDE_CONFIG_DIR"),
    "has_tok": bool(tok_val),
    "tok_hash": hashlib.sha256(tok_val.encode("utf-8")).hexdigest()[:12] if tok_val else "",
}
(out_dir / "lg-claude-env.json").write_text(json.dumps(rec), encoding="utf-8")
print("# Sparks login test\n\n## Summary\nNote from login test.\n\n## Topics\n### Login check\nBody line.")
PY
cat > "$T/lg-bin/account" <<'PY'
#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

cap = Path(os.environ["SPARKS_LG_CAP"])
(cap / "lg-acct-args.json").write_text(json.dumps(sys.argv[1:]), encoding="utf-8")
(cap / "lg-acct-env.json").write_text(
    json.dumps({"claude_repos_json": os.environ.get("CLAUDE_REPOS_JSON")}),
    encoding="utf-8",
)
mode = os.environ.get("LG_ACCT_MODE", "pick-tk")
if mode == "pick-tk":
    tk = (cap / "lg-tk-real.txt").read_text(encoding="utf-8").strip()
    print(json.dumps({"account": "tkrow", "home": tk, "env": {"CLAUDE_CONFIG_DIR": tk}}))
    sys.exit(0)
if mode == "pick-def":
    print(json.dumps({"account": "defrow", "home": str(cap / "lg-acct-oa"), "env": {}}))
    sys.exit(0)
if mode == "exit3":
    print(json.dumps({"account": None, "skipped": [["tkrow", "fenced off vault"]]}))
    sys.exit(3)
if mode == "exit3-torn":
    print(json.dumps({"account": None, "skipped": [["registry", "the registry does not read (torn?): x"]]}))
    sys.exit(3)
if mode == "exit4":
    print(json.dumps({"account": None, "error": "no accounts registry"}))
    sys.exit(4)
if mode == "bad-json":
    print("{not-json")
    sys.exit(0)
print("unexpected output")
sys.exit(2)
PY
chmod +x "$T/lg-bin/claude" "$T/lg-bin/account"

run_lg() {
  env -u CLAUDECODE -u CLAUDE_CONFIG_DIR -u CLAUDE_CODE_OAUTH_TOKEN -u ANTHROPIC_API_KEY \
    -u ANTHROPIC_AUTH_TOKEN -u CLAUDE_REPOS_JSON -u SPARKS_ACCOUNT -u SPARKS_CONFIG \
    -u SPARKS_ROUTE -u SPARKS_LAUNCH -u ACCOUNTS_FILE -u REGATTA_HOME -u REGATTA_LEGACY \
    HOME="$T/lg-u" REGATTA_CONFIG="$T/lg-cfg" GATE_TABLE="$T/lg-models.json" \
    ACCOUNTS_FILE="$T/lg-accts.json" SPARKS_CONFIG="$T/lg-none.json" \
    SPARKS_IN="$T/lg-in" SPARKS_OUT="$T/lg-vault/ideas" SPARKS_ARCHIVE="$T/lg-arch" \
    SPARKS_STATE="$T/lg-state.json" SPARKS_LOG="$T/lg-sparks.log" \
    SPARKS_PROJECTS="$T/lg-proj" SPARKS_REPOS="$T/lg-none.json" \
    SPARKS_WRITTEN=1 SPARKS_COMMIT=0 WHISPER_MODEL="$T/no-model.bin" \
    CLAUDE_BIN="$T/lg-bin/claude" SPARKS_LG_CAP="$T" \
    "$@"
}

rm -f "$T/lg-acct-args.json" "$T/lg-acct-env.json" "$T/lg-claude-env.json"
printf 'Idea one\nToken pick check.\n' > "$T/lg-in/2026-12-13-01.txt"
out=$(run_lg env SPARKS_ACCOUNT="$T/lg-bin/account" LG_ACCT_MODE=pick-tk python3 "$D/bin/sparks")
rc_lg=$?
python3 - "$T" "$out" "$rc_lg" <<'PY'
import json, os, sys
from pathlib import Path

t = Path(sys.argv[1])
out = sys.argv[2]
assert int(sys.argv[3]) == 0, sys.argv[3]
args = json.loads((t / "lg-acct-args.json").read_text(encoding="utf-8"))
vault_real = (t / "lg-vault-real.txt").read_text(encoding="utf-8").strip()
assert args == ["pick", "--repo", vault_real, "--json"], args
ce = json.loads((t / "lg-claude-env.json").read_text(encoding="utf-8"))
tk_real = (t / "lg-tk-real.txt").read_text(encoding="utf-8").strip()
assert Path(ce["config_dir"]).resolve() == Path(tk_real).resolve(), ce
exp_hash = (t / "lg-tok-hash.txt").read_text(encoding="utf-8").strip()
assert ce["has_tok"] and ce["tok_hash"] == exp_hash, ce
tok = "-".join(("fkl", "tkn", "s01", "qz9"))
assert tok not in out
for md in (t / "lg-vault" / "ideas").glob("*.md"):
    assert tok not in md.read_text(encoding="utf-8")
PY
ok $? "sparks login: account pick sets CLAUDE_CONFIG_DIR and loads .oauth-token via gate without printing token"

rm -f "$T/lg-acct-args.json" "$T/lg-acct-env.json" "$T/lg-claude-env.json"
printf 'Idea two\nDefault home pick.\n' > "$T/lg-in/2026-12-13-02.txt"
out=$(run_lg env SPARKS_ACCOUNT="$T/lg-bin/account" LG_ACCT_MODE=pick-def python3 "$D/bin/sparks")
rc_lg=$?
python3 - "$T" "$out" "$rc_lg" <<'PY'
import json, sys
from pathlib import Path

t = Path(sys.argv[1])
assert int(sys.argv[3]) == 0, sys.argv[3]
ce = json.loads((t / "lg-claude-env.json").read_text(encoding="utf-8"))
assert ce["config_dir"] is None, ce
assert "account" not in sys.argv[2], sys.argv[2]
PY
ok $? "sparks login: default account pick leaves CLAUDE_CONFIG_DIR unset without fallback log"

rm -f "$T/lg-acct-args.json" "$T/lg-acct-env.json" "$T/lg-claude-env.json"
printf 'Idea three\nPreset dir kept.\n' > "$T/lg-in/2026-12-13-03.txt"
out=$(run_lg env SPARKS_ACCOUNT="$T/lg-bin/account" CLAUDE_CONFIG_DIR="$T/lg-acct-oa" python3 "$D/bin/sparks")
rc_lg=$?
python3 - "$T" "$rc_lg" <<'PY'
import json, sys
from pathlib import Path
t = Path(sys.argv[1])
assert int(sys.argv[2]) == 0, sys.argv[2]
assert not (t / "lg-acct-args.json").exists()
ce = json.loads((t / "lg-claude-env.json").read_text(encoding="utf-8"))
assert ce["config_dir"] == str(t / "lg-acct-oa"), ce
PY
ok $? "sparks login: preset CLAUDE_CONFIG_DIR is kept and skips account pick"

rm -f "$T/lg-acct-args.json" "$T/lg-acct-env.json" "$T/lg-claude-env.json"
out=$(run_lg env SPARKS_ACCOUNT="$T/lg-bin/account" python3 - "$D/bin/sparks" <<'PY'
import importlib.machinery, importlib.util, io, contextlib, os, sys
os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = "-".join(("pre", "set", "tk", "99"))
ld = importlib.machinery.SourceFileLoader("sparks_pre", sys.argv[1])
mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("sparks_pre", ld))
ld.exec_module(mod)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    env = mod.claude_env()
assert env.get("CLAUDE_CODE_OAUTH_TOKEN") == os.environ["CLAUDE_CODE_OAUTH_TOKEN"]
assert buf.getvalue() == ""
PY
)
rc_lg=$?
if [ "$rc_lg" = 0 ] && [ ! -f "$T/lg-acct-args.json" ]; then
  ok 0 "sparks login: preset login token var is kept and skips account pick"
else
  ok 1 "sparks login: preset login token var is kept and skips account pick"
fi

rm -f "$T/lg-acct-args.json" "$T/lg-acct-env.json" "$T/lg-claude-env.json"
printf 'Idea four\nExit 3 fallback.\n' > "$T/lg-in/2026-12-13-04.txt"
out=$(run_lg env SPARKS_ACCOUNT="$T/lg-bin/account" LG_ACCT_MODE=exit3 python3 "$D/bin/sparks")
rc_lg=$?
python3 - "$T" "$out" "$rc_lg" <<'PY'
import json, sys
from pathlib import Path

t = Path(sys.argv[1])
out = sys.argv[2]
assert int(sys.argv[3]) == 0, sys.argv[3]
assert (t / "lg-acct-args.json").exists()
ce = json.loads((t / "lg-claude-env.json").read_text(encoding="utf-8"))
assert ce["config_dir"] is None, ce
assert "no eligible account (exit 3)" in out, out
assert "fenced off vault" not in out, out
PY
ok $? "sparks login: account pick exit 3 falls back with one log line and omits skipped details"

rm -f "$T/lg-acct-args.json" "$T/lg-acct-env.json" "$T/lg-claude-env.json"
printf 'Idea five\nMissing tool fallback.\n' > "$T/lg-in/2026-12-13-05.txt"
out=$(run_lg env SPARKS_ACCOUNT="" python3 "$D/bin/sparks")
rc_lg=$?
python3 - "$T" "$out" "$rc_lg" <<'PY'
import json, sys
from pathlib import Path

t = Path(sys.argv[1])
out = sys.argv[2]
assert int(sys.argv[3]) == 0, sys.argv[3]
assert not (t / "lg-acct-args.json").exists()
ce = json.loads((t / "lg-claude-env.json").read_text(encoding="utf-8"))
assert ce["config_dir"] is None, ce
assert "account tool not installed" in out, out
PY
ok $? "sparks login: missing account tool falls back with one log line"

rm -f "$T/lg-acct-args.json"
run_lg env SPARKS_ACCOUNT="$T/lg-bin/account" python3 - "$D/bin/sparks" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, json, os, sys
from pathlib import Path

ld = importlib.machinery.SourceFileLoader("sparks_noenv", sys.argv[1])
mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("sparks_noenv", ld))
ld.exec_module(mod)
# An answer with no `env` is unreadable: its `home` is never set as CLAUDE_CONFIG_DIR.
home = str(Path.home() / ".claude")
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    got = mod._parse_pick_result(0, json.dumps({"account": "defrow", "home": home}))
assert got is None, got
assert "returned unreadable output" in buf.getvalue(), buf.getvalue()
# A core without gate.claude_env keeps the inherited login and never asks account.
del mod.gate.claude_env
env = mod.claude_env()
assert "CLAUDE_CONFIG_DIR" not in env, env
assert "CLAUDECODE" not in env
assert not (Path(os.environ["SPARKS_LG_CAP"]) / "lg-acct-args.json").exists()
PY
r_ne=$?
ok "$r_ne" "sparks login: an answer with no env falls back; a core without gate.claude_env picks nothing"

out=$(run_lg python3 - "$D/bin/sparks" "$T/lg-torn.json" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, json as _json, os, sys
from pathlib import Path as _P

sparks_path, torn_path = sys.argv[1], sys.argv[2]
cap = _P(torn_path).parent
os.environ["SPARKS_REPOS"] = torn_path
ld = importlib.machinery.SourceFileLoader("sparks_torn", sparks_path)
mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("sparks_torn", ld))
ld.exec_module(mod)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    env = mod.claude_env()
assert "repo registry unreadable" in buf.getvalue(), buf.getvalue()
assert "CLAUDE_CONFIG_DIR" not in env
assert "CLAUDECODE" not in env
# Also exercise bad account path, common.tool returning None, and exit-3 torn skipped reason:
os.environ["SPARKS_REPOS"] = str(cap / "lg-none.json")
mod.CFG["repos"] = None
os.environ["SPARKS_ACCOUNT"] = str(cap / "no-such-account")
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    mod.claude_env()
assert "account tool unavailable" in buf.getvalue(), buf.getvalue()
del os.environ["SPARKS_ACCOUNT"]
mod.common.tool = lambda name: None
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    mod.claude_env()
assert "account tool not installed" in buf.getvalue(), buf.getvalue()
# Anchor fallback via repos.json knowledge entry when SPARKS_OUT is unset + exit3-torn/bad-json/exit2:
del os.environ["SPARKS_OUT"]
os.environ["SPARKS_REPOS"] = str(cap / "lg-repos.json")
os.environ["SPARKS_PROJECTS"] = str(cap)
os.environ["SPARKS_ACCOUNT"] = str(cap / "lg-bin/account")
os.environ["LG_ACCT_MODE"] = "exit3-torn"
ld2 = importlib.machinery.SourceFileLoader("sparks_know", sparks_path)
mod2 = importlib.util.module_from_spec(importlib.util.spec_from_loader("sparks_know", ld2))
ld2.exec_module(mod2)
(cap / "lg-acct-args.json").unlink(missing_ok=True)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    mod2.claude_env()
assert "repo registry unreadable (exit 3)" in buf.getvalue(), buf.getvalue()
args = _json.loads((cap / "lg-acct-args.json").read_text(encoding="utf-8"))
assert args == ["pick", "--repo", (cap / "lg-vault-real.txt").read_text(encoding="utf-8").strip(), "--json"], args
for m, expected in (("bad-json", "returned unreadable output"), ("boom", "failed (exit 2)")):
    os.environ["LG_ACCT_MODE"] = m
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        env_fb = mod2.claude_env()
    assert expected in buf.getvalue(), (m, buf.getvalue())
    assert "CLAUDE_CONFIG_DIR" not in env_fb
# Active CFG["repos"] overrides common.repos_json() in both _repo_registry_unreadable and CLAUDE_REPOS_JSON:
import subprocess as _sp
torn_cfg = cap / "lg-cfg-torn"
(torn_cfg / "wharf").mkdir(parents=True, exist_ok=True)
(torn_cfg / "wharf" / "repos.json").write_text("broken json", encoding="utf-8")
sub_script = (
    "import contextlib, importlib.machinery, importlib.util, io, json, os, sys; "
    "ld = importlib.machinery.SourceFileLoader('sparks_p', sys.argv[1]); "
    "mod = importlib.util.module_from_spec(importlib.util.spec_from_loader('sparks_p', ld)); "
    "ld.exec_module(mod); buf = io.StringIO(); "
    "\nwith contextlib.redirect_stdout(buf): env = mod.claude_env()\n"
    "print(json.dumps({'out': buf.getvalue(), 'dir': env.get('CLAUDE_CONFIG_DIR')}))"
)
# Probe 1A: valid SPARKS_REPOS + torn REGATTA_CONFIG/wharf/repos.json (CLAUDE_REPOS_JSON unset)
e1 = dict(os.environ, REGATTA_CONFIG=str(torn_cfg), SPARKS_REPOS=str(cap / "lg-repos.json"),
          SPARKS_CONFIG=str(cap / "lg-none.json"), SPARKS_ACCOUNT=str(cap / "lg-bin/account"),
          LG_ACCT_MODE="pick-tk")
e1.pop("CLAUDE_REPOS_JSON", None)
e1.pop("SPARKS_OUT", None)
(cap / "lg-acct-env.json").unlink(missing_ok=True)
r1 = _sp.run([sys.executable, "-c", sub_script, sparks_path], env=e1, stdin=_sp.DEVNULL,
             capture_output=True, text=True, timeout=30, check=True)
d1 = _json.loads(r1.stdout)
assert "repo registry unreadable" not in d1["out"], d1
assert _json.loads((cap / "lg-acct-env.json").read_text(encoding="utf-8")) == {
    "claude_repos_json": str(cap / "lg-repos.json")
}
assert d1["dir"]
# Probe 1B: config "repos" key sets CLAUDE_REPOS_JSON when SPARKS_REPOS is unset
cfg_file = cap / "lg-sparks-repos.json"
cfg_file.write_text(_json.dumps({"repos": str(cap / "lg-repos.json")}), encoding="utf-8")
e2 = dict(os.environ, REGATTA_CONFIG=str(cap / "lg-cfg"), SPARKS_CONFIG=str(cfg_file),
          SPARKS_ACCOUNT=str(cap / "lg-bin/account"), LG_ACCT_MODE="pick-tk")
e2.pop("SPARKS_REPOS", None)
e2.pop("CLAUDE_REPOS_JSON", None)
e2.pop("SPARKS_OUT", None)
(cap / "lg-acct-env.json").unlink(missing_ok=True)
r2 = _sp.run([sys.executable, "-c", sub_script, sparks_path], env=e2, stdin=_sp.DEVNULL,
             capture_output=True, text=True, timeout=30, check=True)
d2 = _json.loads(r2.stdout)
assert "repo registry unreadable" not in d2["out"], d2
assert _json.loads((cap / "lg-acct-env.json").read_text(encoding="utf-8")) == {
    "claude_repos_json": str(cap / "lg-repos.json")
}
# Probe 1C: pre-existing CLAUDE_REPOS_JSON is replaced when SPARKS_REPOS differs
e3 = dict(os.environ, REGATTA_CONFIG=str(cap / "lg-cfg"), SPARKS_CONFIG=str(cap / "lg-none.json"),
          SPARKS_REPOS=str(cap / "lg-repos.json"), CLAUDE_REPOS_JSON=str(cap / "lg-torn.json"),
          SPARKS_ACCOUNT=str(cap / "lg-bin/account"), LG_ACCT_MODE="pick-tk")
e3.pop("SPARKS_OUT", None)
(cap / "lg-acct-env.json").unlink(missing_ok=True)
r3 = _sp.run([sys.executable, "-c", sub_script, sparks_path], env=e3, stdin=_sp.DEVNULL,
             capture_output=True, text=True, timeout=30, check=True)
d3 = _json.loads(r3.stdout)
assert "repo registry unreadable" not in d3["out"], d3
assert _json.loads((cap / "lg-acct-env.json").read_text(encoding="utf-8")) == {
    "claude_repos_json": str(cap / "lg-repos.json")
}
PY
)
rc_lg=$?
ok "$rc_lg" "sparks login: torn registry, unavailable tool, missing peer, active repos override, and knowledge-repo anchor"

ACCT=$(python3 "$D/../regatta/bin/regatta" which account 2>/dev/null) || ACCT=""
if [ -n "$ACCT" ]; then
  help_out=$("$ACCT" pick --help 2>&1)
  if printf '%s\n' "$help_out" | grep -q -- '--repo' && printf '%s\n' "$help_out" | grep -q -- '--json'; then
    ok 0 "lighthouse's account pick keeps the --repo and --json flags sparks expects"
  else
    ok 1 "lighthouse's account pick keeps the --repo and --json flags sparks expects"
  fi
  rm -f "$T/lg-claude-env.json"
  printf 'Idea six\nReal account missing registry.\n' > "$T/lg-in/2026-12-13-06.txt"
  out=$(run_lg env -u ACCOUNTS_FILE -u SPARKS_ACCOUNT python3 "$D/bin/sparks")
  rc_lg=$?
  python3 - "$T" "$out" "$rc_lg" <<'PY'
import json, sys
from pathlib import Path
t = Path(sys.argv[1])
out = sys.argv[2]
assert int(sys.argv[3]) == 0, sys.argv[3]
ce = json.loads((t / "lg-claude-env.json").read_text(encoding="utf-8"))
assert ce["config_dir"] is None, ce
assert "account registry missing (exit 4)" in out, out
PY
  ok $? "sparks login: real account peer missing accounts.json (exit 4) falls back cleanly"
else
  echo "  skipped: lighthouse is not installed here (an install of sextant alone)"
fi

# pitch (renders S1): the renders' checker and builder, stdlib Python and temp dirs, any OS
bash "$D/tests/pitch.sh" >"$T/pitch.log" 2>&1; pr=$?; grep -E '^  FAIL|passed in|failed in' "$T/pitch.log"; [ "$pr" = 0 ] || tail -n 30 "$T/pitch.log"; ok "$pr" "pitch's suite (tests/pitch.sh)"
if [ -n "$nav" ]; then
  wait "$nav"; nr=$?; nav=; echo "== navigate's log"; cat "$T/navigate.log"; ok "$nr" "tests/navigate.sh: the navigator, on fakes"
fi
sh -n "$D/install.sh"; ok $? "install.sh parses"
sh "$D/install.sh" --bogus >/dev/null 2>&1; [ $? = 2 ]; ok $? "install.sh refuses an unknown verb"
exit $rc
