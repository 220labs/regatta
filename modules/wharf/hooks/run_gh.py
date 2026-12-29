#!/usr/bin/env python3
"""What an unattended Claude run may not do with GitHub's CLI: its launch-time deny rules, beside the gh gate
(docs/vendor-github-parity-redo-2026-12-21.md, S4; R1, R2, R20).

    python3 run_gh.py claude-rules [--core DIR --repo PATH]
        Claude's deny rules, one a line (wharf-runs' dispatch appends them to its `denied=(…)`); with --core, the
        regatta core's hooks folder, the confidential fence for a run in PATH is added (gh_fence), and a core or table
        that will not import or read gives the one rule that denies every gh call
    python3 run_gh.py git-cred-env HELPER
        the GIT_CONFIG_* lines that name HELPER (the gate's git-credential) where the host's git helper is gh's; nothing
        where it is not, exit 3 where git does not answer: the caller then leaves the gate and GH_NO_TOKEN off, as it
        does on any other failure

Why (D1 B of docs/vendor-github-parity-2026-12-18.md; redone 2026-12-21): every `gh` a session starts by name now goes
through `modules/wharf/gate/gh` first on PATH (put there by dispatch for dispatched Claude runs and by lighthouse's
`hooks/tool_path.py` for any session with a `CLAUDE_ENV_FILE`, together with `GH_TOKEN=gh-gate`, the core's
`GH_NO_TOKEN`, and git's `!<gate>/git-credential` helper where the host's helper is gh's). The gate reads its context
from the core's run record (R19), judges the words, folder and files against `hooks/gh_policy.py` (R1, R2, R6-R10),
signs writes with the machine account's token (R11), brakes writes to the run's own pull request and opens its own pull
requests as drafts (R9), enforces the confidential fence over words, `GH_REPO`, remotes and git url rewrites (R10),
and leaves `gh-owner` for one plain command the owner answered `ask` for in an attended session (R12).

What these Claude deny rules keep (belt beside the gate, for a call that leaves PATH by a full path, `command -p` or
`env -i`, where `GH_TOKEN=gh-gate` also signs gh out): every verb path `gh_policy.UNATTENDED` and `gh_policy.ALWAYS`
refuse unattended (with built-in aliases from `gh_reference.tsv`; `codespace ports`, a verb and a group with an open
child `visibility`, is denied bare and with flags, never by prefix), `gh_policy.UNATTENDED_FLAGS` (`repo edit
--visibility|--default-branch`, `release delete --cleanup-tag`), `gh_policy.ALWAYS_FLAGS` (`pr close|merge
--delete-branch/-d`), `repo sync`,
`--web`, flag-before-verb starts, GraphQL mutations and REST landing paths (`pulls/*/merge`, `pulls/*/update-branch`),
plus every confidential-fence rule (including `gh_policy.WIDE` verbs and their aliases). The rows for what D1 B opened
(ordinary PR/issue/label/release/workflow/run/repo writes and REST writes on `gh_policy.WRITES`, plus GraphQL queries)
are gone so they reach the gate. Each text is spelled three ways (command start, after a space, after a slash; plain
verbs end at a word's end via `_spell`). A missing or unreadable `gh_policy` table fails closed to `Bash(gh:*)`.

What the gate holds and what R5 leaves out: the gate judges every `gh` started by name, fails closed on an unreadable
table, registry, git config or crash, and never trusts environment variables for its context or registry. Outside the
gate (R5, same-user threat model): a `gh` started by path or `command -p` that also drops `GH_NO_TOKEN`, a process that
reads a credential directly or forces `GH_PAGER`/`PAGER`/`GH_EDITOR`/`GH_PATH` on a write (which sees the write's
token), a detached process that writes its own run record, a `git` put first on PATH that answers the gate otherwise
than gh, a write naming `<tenant>.ghe.com` or `github.localhost`, a wrapper `gh` behind the gate that clears its
environment before restarting the gate, and the branch/fence limits listed in `docs/vendor-github-parity-redo-2026-12-21.md`
("Left open") and `.claude/rules/traps-guards.md`.

Two roads until S7 retires the words road: when `common.GH_GATE_FIRST` is true, checkpoint's `vendor_denied` passes the
bare word `gh` through to the gate in a text its `gate_text()` finds whole (refusing any other, path-qualified `gh` and
`pr merge|ready`); without the gate first on PATH,
a vendor run still goes through the words road below (`plain()`, `read_denied()`, `VENDOR_READS`, `VENDOR_FLAGS`).
"""
import fnmatch
import os
import re
import subprocess
import sys
from urllib.parse import unquote

# A flag before the verb path hides it from a text rule and is refused on every road by gh_policy (`gh -R o/r pr view`
# is written `gh pr view -R o/r`).
FLAG_FIRST = ("gh -*", "gh pr -*", "gh issue -*", "gh run -*", "gh repo -*", "gh release -*", "gh codespace -*",
              "gh cs -*", "gh org -*")
# REST paths off gh_policy.WRITES that land or update a PR, plus GraphQL mutations (which a text rule can match by
# path without denying allowed WRITES routes or GraphQL queries).
API_DENIED = ("gh api*graphql*mutation", "gh api*mutation*graphql*",
              "gh api*pulls/*/merge*", "gh api*pulls/*/update-branch*")
# the confidential fence: what reaches any repository the token does, denied where a fence is drawn
FENCED_API = ("graphql", "search", "notifications", "user", "users", "orgs", "organizations", "issues", "events",
              "networks", "gists", "repositories", "feeds", "installation", "teams", "enterprises")
# the roads that name no slug (the split's probe 17): a placeholder gh fills from the checked-out branch, and a
# search text gh joins to its query unescaped
FENCED_NO_SLUG = ("gh api *:branch*", "gh api *{branch*",
                  "gh pr list *-S*", "gh pr list *--search*", "gh pr ls *-S*", "gh pr ls *--search*",
                  "gh issue list *-S*", "gh issue list *--search*", "gh issue ls *-S*", "gh issue ls *--search*")
# whole-line rules, each spelled once: GH_REPO, gh's base-repository key in git's config (gh reads it, `git remote
# -v` never prints it), and git's url rewrite, which hands gh a confidential base with no slug written whole (the
# split's review, a scratch probe on git 2.43)
# (`*nsteadOf*`: `insteadOf` and `pushInsteadOf`, which gh falls back to when a fetch URL has no host; the build
# review, 2026-12-03)
FENCED_WHOLE = ("*GH_REPO=*", "*gh-resolved*", "*nsteadOf*", "*nsteadof*", "*GIT_CONFIG_*gh *")
# a percent-encoded slug in a git remote, which gh decodes when it maps the remote to a repository, and a `gh api`
# endpoint that starts with a dot segment or a double slash (`../notifications`, `./search/code`, `//user`), which
# the slash-led dot rules miss (the build review, 2026-12-03); a git rule names a command that sets a remote, or
# github.com, before the `%`: a whole-line `remote` or `github` denied `git log --remotes --format=%H` and `git log
# .github/x --format=%s` (its round 2), while `git log --format=%H` and `git for-each-ref refs/remotes …` pass
FENCED_LATE = ("git remote *%*", "git * remote *%*", "git config *%*", "git * config *%*", "git clone *%*",
               "git * clone *%*", "git *github.com*%*", "gh api .*", "gh api /.*", "gh api //*")
SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
OPEN = (False, frozenset())   # no confidential scope the run is outside: no fence
# every gh call, main's one rule: Claude Code reads it past `env`, `cd x &&` and a path (each subcommand, its
# command reduced to its name), and an after-a-space spelling would deny prose such as `-m "note the gh fence"`
WHOLE = ("gh:*",)


def _spell(text: str) -> list:
    """One denied text, as Claude's rules: the command's start, after a space, after a slash. A plain verb ends at a
    word's end, as the `:*` prefix does: `* gh co*` would deny `git commit -m "let gh comment"` (build review,
    2026-11-27), so the after-space and after-slash forms are each spelled twice, the verb then a space, and the verb
    ending the text."""
    if "*" in text:
        tail = "" if text.endswith("*") else "*"
        return ["Bash(%s%s)" % (text, tail), "Bash(* %s%s)" % (text, tail), "Bash(*/%s%s)" % (text, tail)]
    return ["Bash(%s:*)" % text, "Bash(* %s *)" % text, "Bash(* %s)" % text, "Bash(*/%s *)" % text,
            "Bash(*/%s)" % text]


def _spell_exact(text: str) -> list:
    """One exact command (no trailing arguments) in the same three positions: for a verb that is also a group with an
    open subcommand (`codespace ports` beside `codespace ports visibility`), where a `:*` prefix would deny the child."""
    return ["Bash(%s)" % text, "Bash(* %s)" % text, "Bash(*/%s)" % text]


def _policy_texts(fenced: bool) -> "tuple | None":
    """(texts for _spell, texts for _spell_exact) read directly from gh_policy's table (S4, never a copy), or None
    when gh_policy or its snapshot will not read (caller fails closed to WHOLE)."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)   # cq: path-load gh_policy sits beside this file
    try:
        import gh_policy
        t = gh_policy.table()
    except Exception:  # cq: broad-except an unreadable policy denies every gh call (R3)
        return None
    if t is None:
        return None
    verbs, aliases = t
    whole, exact, seen_w, seen_e = [], [], set(), set()

    def add_group(refused: dict) -> None:
        def add_path(path: tuple, canon: tuple) -> None:
            text = "gh " + " ".join(path)
            # A verb that is also a group with an open child (`codespace ports` vs `codespace ports visibility`): deny
            # bare and with any flag (`-*`), since gh_policy refuses any positional on it anyway.
            open_child = canon in verbs and any(
                v[:len(canon)] == canon and v != canon and not gh_policy._row(v, refused, verbs) for v in verbs
            )
            if open_child:
                if text not in seen_e:
                    seen_e.add(text)
                    exact.append(text)
                fl = text + " -*"
                if fl not in seen_w:
                    seen_w.add(fl)
                    whole.append(fl)
            elif text not in seen_w:
                seen_w.add(text)
                whole.append(text)

        for p in sorted(refused):
            add_path(p, p)
        for alias, target in sorted(aliases.items()):
            exp = gh_policy.expand(target, aliases)
            if gh_policy._row(exp, refused, verbs):
                covered = any(
                    gh_policy._row(alias[:k], refused, verbs)
                    or (alias[:k] in aliases and gh_policy._row(gh_policy.expand(aliases[alias[:k]], aliases), refused, verbs))
                    for k in range(1, len(alias))
                )
                if not covered:
                    add_path(alias, exp)
            else:
                for p in sorted(refused):
                    if len(p) > len(exp) and p[:len(exp)] == exp:
                        add_path(alias + p[len(exp):], p)

    # Emit the open set first, then add WIDE when fenced so the fenced rule list is always a strict superset of open.
    add_group({**gh_policy.ALWAYS, **gh_policy.UNATTENDED})
    if fenced:
        add_group(dict.fromkeys(gh_policy.WIDE, "wide"))

    for path, (flag_names, _) in sorted((*gh_policy.UNATTENDED_FLAGS.items(), *gh_policy.ALWAYS_FLAGS.items())):
        vflags = verbs.get(path, {})
        for fname in flag_names:
            whole.append("gh %s* --%s*" % (" ".join(path), fname))
            short = vflags.get(fname, ("", ""))[0]
            if short:
                whole.append("gh %s* -%s*" % (" ".join(path), short))
    # Deny `gh repo sync` whole on Claude's belt: text rules cannot tell a remote positional from -b/-s values,
    # and the design permits Claude's belt to be stricter than the gate (R2, S4).
    whole.append("gh repo sync")
    return whole, exact


def gh_fence(common: object, repo: str, read: "tuple | None" = None) -> "tuple | None":
    """(fenced, slugs) for a run in REPO, from one read of the registry through the regatta core's COMMON: fenced when
    a confidential scope exists that the run is not in, slugs the `owner/name` of each repository such a scope lists
    (scope_of_repo's rule per scope, as dispatch's path fence), and that name under the registry's `machine_account`,
    where github-repo makes a repository and GitHub keeps it until the owner accepts the transfer. None when it cannot tell (a torn registry, a crash):
    the caller then denies every gh call. No registry file is no scope (OPEN), as every fence reads it. READ: a
    `common.read_registry()` answer the caller already holds, so a run judged for several starts reads it once."""
    try:
        reg, torn = read if read is not None else common.read_registry()
        if torn:
            return None
        # one read decides scopes and slugs alike: with no file, reg=None would make confidential_scopes read it
        # again, and a file written between the two reads fenced the run with no slug (the landing review)
        conf = common.confidential_scopes(reg=reg if reg is not None else {})
        repos = (reg or {}).get("repos") or {}
        mykey = common.repo_key(str(repo)) if repo else None
        fenced, slugs, maker = False, set(), (reg or {}).get("machine_account")
        for n, sc in conf.items():
            if mykey and common.scope_of_repo(mykey, reg={"scopes": {n: sc}, "repos": repos})[0] == n:
                continue
            fenced = True
            members = sc.get("repos") or []
            for key, entry in repos.items():
                slug = entry.get("github") if isinstance(entry, dict) else None
                if not (isinstance(slug, str) and SLUG_RE.fullmatch(slug)):  # `$` would pass a trailing newline
                    continue
                if any(common.entry_takes(e, k) for k in {key, common.repo_key(key)} for e in members):
                    slugs.add(slug)
                    made = "%s/%s" % (maker, slug.split("/")[1])
                    if isinstance(maker, str) and SLUG_RE.fullmatch(made):
                        slugs.add(made)
        return fenced, frozenset(slugs)
    except Exception:  # cq: broad-except a fence that cannot be read denies every gh call
        return None


def claude_rules(fence: "tuple | None" = OPEN) -> list:
    """Claude's deny rules for the whole list, in a fixed order; FENCE as gh_fence() gives it (None: every gh call)."""
    if fence is None:
        return ["Bash(%s)" % w for w in WHOLE]
    fenced, slugs = fence
    got = _policy_texts(fenced)
    if got is None:
        return ["Bash(%s)" % w for w in WHOLE]
    texts, exact = got
    texts += list(FLAG_FIRST) + list(API_DENIED) + ["gh *--web"]
    if fenced:
        # wildcards, never `:*` prefixes: Claude Code reads `Bash(p:*)` as `p` followed by a space, so
        # `gh api search:*` would pass `gh api search/code?q=x`; a flag or a URL before the endpoint is denied whole
        texts += ["gh api " + p + e + "*" for e in FENCED_API for p in ("", "/")]
        # a URL in any case (Claude Code's wildcards are case-sensitive: `HTTPS://` passed `gh api http*`), and any
        # percent-encoding where a slug or an endpoint is read: GitHub decodes `/repos/acme/hidden-k%62` onto the
        # repository (anonymous probes, build review, 2026-11-28)
        texts += ["gh api -*", "gh api *://*", "gh api */../*", "gh api */..;*", "gh api *%*", "gh *://*%*",
                  "gh *-R*%*", "gh *--repo*%*"]
        # a slug in a git command too: gh reads its repository from the checkout's remotes, so `git remote add
        # upstream <a confidential URL>` and then a slug-free `gh pr list` would read it (build review, 2026-11-28)
        for s in sorted(slugs):
            texts += [p + v for v in sorted({s, s.lower()}) for p in ("gh *", "git *")]
            # gh api fills `{owner}` (and `:owner`) from the checkout's remote, the owner the open repositories share
            texts += ["gh *" + o + "/" + n for n in sorted({s.split("/", 1)[1], s.split("/", 1)[1].lower()})
                      for o in ("{owner}", ":owner")]
    rules = [r for t in texts for r in _spell(t)] + [r for t in exact for r in _spell_exact(t)]
    if fenced:
        # after the stopped branch's list, kept in its order (the split's R6): GH_REPO first, then the no-slug roads
        rules.append("Bash(%s)" % FENCED_WHOLE[0])
        rules += [r for t in FENCED_NO_SLUG for r in _spell(t)]
        rules += ["Bash(%s)" % w for w in FENCED_WHOLE[1:]]
        rules += [r for t in FENCED_LATE for r in _spell(t)]
    return rules



# ---- the words road (runs-gh-split S2): a vendor run's one plain gh command, each word on a list ------------------
# One shell word made only of text every shell reads as itself (bash 5.2, dash and busybox ash run in the suite's
# differential; zsh and bash 3.2 where the host has them): bare characters no shell gives a meaning to in a word
# (letters, digits, `_ . / : = , @ % + -`; no `=` first, which zsh reads as a command's path), a single-quoted run of
# printable ASCII (never two touching: zsh's RC_QUOTES reads `''` inside one as a quote), or a double-quoted run
# without `"`, `$`, a backtick, a backslash or `!`. There is no escape character, so taking the quotes off is one
# substitution and cannot disagree with a shell.
_WORD = r"(?!=)(?:[A-Za-z0-9_./:=,@%+-]|'[ -&(-~]*'(?!')|\"[ #%-\[\]-_a-~]*\")+"
PLAIN_ARGS = r"(?: +%s)* *" % _WORD   # after the program's own bytes: no path, wrapper or assignment
WORD_RE = re.compile(_WORD)
QUOTE_RE = re.compile(r"'([^']*)'|\"([^\"]*)\"")
VENDOR_READS = frozenset((("pr", "view"), ("pr", "list"), ("pr", "ls"), ("pr", "checks"), ("pr", "diff"),
                          ("pr", "status"), ("run", "view"), ("run", "list"), ("run", "ls"), ("run", "watch"),
                          ("issue", "view"), ("issue", "list"), ("issue", "ls")))
# Every word that starts with `-` is one of these (a long one may carry `=value`). No flag's arity is modelled:
# whichever way gh reads the next word, as a value or as a flag, every flag it reads is listed, and a value that starts
# with `-` is refused (written `--search=-label:x`). Off the list on purpose: `-w`/`--web` (a browser), `-X`, `-f`,
# `-F`, `--input` (a method or a body), `-H` (an Accept header turns a read into a diff of any repository), `-t`
# (a template), and every short form of a long one listed but `-R`, `-q` and `-L`.
VENDOR_FLAGS = frozenset("""-R --repo -q --jq --json -L --limit --state --branch --head --base --search --label --author
    --comments --name-only --patch --watch --fail-fast --required --interval --log --log-failed --job --attempt
    --exit-status --workflow --event --status --commit --user --created --all --paginate --slurp""".split())
API_REPO_RE = re.compile(r"^/?repos/[^/]+/[^/]")
# the flags whose value gh writes into a search query as a qualifier (pr and issue list switch to search with them);
# gh quotes a value only when it holds a blank or a quote, so a fenced run's value may hold neither a parenthesis nor
# a blank (`--label 'x)OR(user:acme'`, the build review: not probed on GitHub, refused all the same)
QUALIFIER_FLAGS = ("--label", "--author", "--head", "--base")
# endpoints under an open repository that return another repository's content with no slug in the text: an issue's
# timeline (a cross-reference carries its source issue's title and body), events, forks (private ones included) and a
# compare whose head names a fork in the same network (`main...acme:hidden-kb:main`); refused where fenced (round 2)
CROSS_RE = re.compile(r"(?:^|/)(?:timeline|events|forks)(?:[/?#;]|$)|/compare/[^?#]*:", re.I)
DOTS_RE = re.compile(r"(^|/)(\.|%2e)+(;[^/?]*)?(/|\?|$)", re.I)
# gh api's placeholders (its placeholderRE, pkg/cmd/api/api.go, v2.103.3, read): `{name}` and `:owner`, `:repo`,
# `:branch`, filled from the checkout; a fenced run keeps only a leading `repos/{owner}/{repo}` (or `:owner/:repo`),
# which the remotes it is judged by fill (probe 17: `{branch}` names a repository after a checked-out branch)
PLACEHOLDER_RE = re.compile(r"\{[a-z_]+\}|:(?:owner|repo|branch)\b", re.I)
OWN_REPO_RE = re.compile(r"^/?repos/(?:\{owner\}/\{repo\}|:owner/:repo)(?=/|\?|$)")


def plain(command: str, program: str = "gh") -> "list | None":
    """The words, quotes taken off, when the whole of COMMAND is one command of PROGRAM, itself a plain word, and plain
    words; else None. Nothing here reads a shell: a text a shell could read any other way does not match."""
    if not isinstance(command, str) or not re.fullmatch(re.escape(program) + PLAIN_ARGS, command):
        return None
    words = [QUOTE_RE.sub(lambda m: m.group(1) if m.group(1) is not None else m.group(2), w)
             for w in WORD_RE.findall(command)]
    # `''=ls` is `=ls` once the quotes are off: whether zsh's `=` expansion reads it is not measured, so it is refused
    return None if any(w.startswith("=") for w in words) else words


def _decoded(text: str) -> str:
    """TEXT with its percent-encoding undone, again until it stops changing (`%2562` is `%62` is `b`)."""
    for _ in range(4):
        d = unquote(text)
        if d == text:
            break
        text = d
    return text


def _squeezed(text: str) -> str:
    """TEXT with `//`, `/./` and `x/../` taken out of its paths, as a server that normalises a path reads it."""
    for _ in range(8):
        t = re.sub(r"/[^/\s]+/\.\./", "/", re.sub(r"/(?:\.?/)+", "/", text))
        if t == text:
            break
        text = t
    return text


def _slug_hit(text: str, slugs) -> bool:
    """True when TEXT names one of SLUGS as `owner/name`, `{owner}/name` or `:owner/name` (gh api fills the owner from
    the checkout's remote), in any case, percent-decoded, with `//`, `/./` and `x/../` squeezed out of its paths. No
    left boundary, so an attached `-Racme/x`, a short-flag cluster or a longer owner reads as the slug (an over-deny);
    the name ends at anything but a letter, a digit, `_` or `-` (`acme/hidden-kb-two` is another repository), so
    `.git` is read as the slug and `acme/hidden-kb.io`, another repository, is over-denied."""
    lows = {text.lower(), _decoded(text).lower()}
    lows |= {_squeezed(low) for low in lows}
    for s in slugs:
        owner, _, name = s.lower().partition("/")
        pat = r"(?:%s|\{owner\}|:owner)/%s(?![a-z0-9_-])" % (re.escape(owner), re.escape(name))
        if any(re.search(pat, low) for low in lows):
            return True
    return False


def slug_denied(text: str, fence=OPEN) -> "str | None":
    """A git command's refusal where TEXT names a slug FENCE fences (gh reads its repository from the remotes a `git
    remote add` writes), or None. The refusal never names a slug."""
    if fence is None or not fence[0] or not _slug_hit(text, fence[1]):
        return None
    return "git (a repository of a confidential scope)"


def read_denied(words: list, fence=OPEN, text: str = "", remotes: str = "") -> "str | None":
    """Why a plain gh command (plain()'s WORDS, `gh` first) is no read a vendor run may make, or None. With FENCE
    OPEN the lists alone judge it, reading neither git nor the registry (checkpoint asks so first); FENCE as gh_fence()
    gives it (None: the registry does not read, so no read passes). TEXT: what else names the repository gh reads (the
    command as written, GH_REPO); REMOTES: the checkout's remotes and `gh-resolved` keys, where a fence is drawn. The
    refusal never repeats a word: it may be a slug."""
    api = words[1:2] == ["api"]
    if not api and tuple(words[1:3]) not in VENDOR_READS:
        return "gh (no read verb on the list)"
    rest = words[2:] if api else words[3:]
    for w in rest:
        if w.startswith("-") and (w.split("=", 1)[0] if w.startswith("--") else w) not in VENDOR_FLAGS:
            return "gh (a flag off the read list)"
    end = rest[0] if api and rest else ""
    if api and (not API_REPO_RE.match(_decoded(end)) or DOTS_RE.search(end) or DOTS_RE.search(_decoded(end))):
        return "gh api (the endpoint comes first and starts repos/<owner>/<name>)"
    if fence is None:
        return "gh (the scope registry does not read)"
    fenced, slugs = fence
    if not fenced:
        return None
    if api and PLACEHOLDER_RE.search(OWN_REPO_RE.sub("", _decoded(end), count=1)):
        return "gh api (a placeholder other than {owner}/{repo}, where a confidential scope is fenced)"
    if api and any(c in end + _decoded(end) for c in "#;"):
        # gh drops a fragment and GitHub may drop a `;` parameter, so the route judged is not the route read
        return "gh api (a # or ; in the endpoint, where a confidential scope is fenced)"
    if api and (CROSS_RE.search(end) or CROSS_RE.search(_decoded(end))):
        return "gh api (an endpoint that reads other repositories, where a confidential scope is fenced)"
    if any(w == "--search" or w.startswith("--search=") for w in rest):
        return "gh (--search, where a confidential scope is fenced)"
    for i, w in enumerate(rest):
        name, eq, val = w.partition("=")
        if name in QUALIFIER_FLAGS:
            val = val if eq else (rest[i + 1] if i + 1 < len(rest) else "")
            if re.search(r"[()\s]", val):
                return "gh (a search qualifier with a parenthesis or a blank, where a confidential scope is fenced)"
    if _slug_hit("\n".join((text, " ".join(words), remotes)), slugs):
        return "gh (a repository of a confidential scope)"
    return None

KEY_SAFE = re.compile(r"[^\x00-\x20\x7f]+")   # any printable non-whitespace git config key
GH_CRED_RE = re.compile(
    r'''(?<![A-Za-z0-9_./-])(?P<gh>"(?:(?:[^"\\]|\\.)*/)?gh"|'(?:[^']*/)?gh'|(?:(?:[^\s"'`;|&!\\]|\\.)*/)?gh)'''
    r'''\s+auth\s+git-credential(?=$|[\s;|&])'''
)
GH_WORD_RE = re.compile(r'''(?<![A-Za-z0-9_.-])gh(?=$|[\s"'`;|&)])''')   # any other gh a helper runs
# a secret written out in a helper's own text: a password that is no variable, command, format or sed's end of a
# pattern, or a token's prefix
CRED_SECRET_RE = re.compile(r'''password=["'\\]*[^\s"'\\$`%/;|&)]|(?<![A-Za-z0-9])(?:gh[pousr]_|github_pat_|glpat-)[A-Za-z0-9]''')


def _cred_url(key: str) -> str:
    """URL pattern inside `credential.<url>.helper`, or '' for bare `credential.helper`."""
    return key[11:-7] if key.startswith("credential.") and key.endswith(".helper") and len(key) > 18 else ""


def _parse_cred_url(url: str) -> tuple:
    """(scheme, normalized_host, path) for a git credential.<url>.helper pattern (user/port stripped, lowercased)."""
    if "://" in url:
        scheme, rest = url.split("://", 1)
        scheme = scheme.lower()
    else:
        scheme, rest = "", url
    auth, _, path = rest.partition("/")
    auth = re.split(r"[?#]", auth, maxsplit=1)[0]
    hostport = auth.rsplit("@", 1)[-1]
    if hostport.startswith("["):
        host = hostport.split("]", 1)[0].lower() + "]"
    else:
        host = hostport.split(":", 1)[0].lower()
    return scheme, host, path.rstrip("/")


def _cred_urls_overlap(u1: str, u2: str) -> bool:
    """True when two git credential URL patterns can both match some concrete URL (case-blind host, user/port
    ignored, wildcard matching, parent/child path prefixes)."""
    s1, h1, p1 = _parse_cred_url(u1)
    s2, h2, p2 = _parse_cred_url(u2)
    if s1 and s2 and s1 != s2:
        return False
    host_ok = (not h1 or not h2 or h1 == h2
               or fnmatch.fnmatchcase(h1, h2) or fnmatch.fnmatchcase(h2, h1)
               or (("*" in h1 or "*" in h2) and h1.split(".")[-1] == h2.split(".")[-1]))
    if not host_ok:
        return False
    return (not p1 or not p2 or p1 == p2 or p1.startswith(p2 + "/") or p2.startswith(p1 + "/")
            or "*" in p1 or "*" in p2)


class GitUnread(Exception):
    """git's credential helpers did not read, or hold one that cannot be carried or would not work behind the gate: no
    GH_NO_TOKEN may be set. Its text never quotes a helper, which may hold a secret."""


def _named_gh(word: str, path: str) -> str:
    """WORD, the gh a helper names, as its text has it, where only that finds the host's gh: it names a folder, a gh is
    there, and PATH holds none but a gate's. '' otherwise: gate/git-credential looks on PATH by itself."""
    name = os.path.expandvars(os.path.expanduser(re.sub(r"\\(.)|[\"']", r"\1", word)))
    if "/" not in name or not (os.path.isfile(name) and os.access(name, os.X_OK)):
        return ""
    for d in path.split(os.pathsep):
        gh = os.path.join(d or ".", "gh")
        try:
            if os.path.isfile(gh) and os.access(gh, os.X_OK):
                with open(gh, "rb") as f:
                    if not f.read(200).partition(b"\n")[2].startswith(b"# The gh gate "):
                        return ""
        except OSError:
            continue
    return word


def git_cred_overrides(helper: str, extra_dirs: "tuple | list" = (), timeout: int = 2) -> "tuple | None":
    """(mark_key, mark_val, [(key, val), ...]): git config entries that name HELPER where the host's credential.*.helper
    chains run `gh auth git-credential` (plain, quoted, by an absolute path, or wrapped such as builder-gh-heal). None
    when none does, or there is no git; GitUnread when git fails, or is slower than TIMEOUT, and where a helper runs gh
    another way (`gh auth token`: GH_NO_TOKEN would be its password), holds a line break (the lines this gives carry
    none), or, to be written again, has a secret in its own text (an environment and a command line show it).
    Entries of the command's scope come after every file's, so each address of gh's is emptied and its whole chain
    written again under it, the login-wide helpers with it, in the files' order; an address that overlaps one (a user's,
    a wildcard, a path) goes with it. The bare `credential.helper` is emptied only where it is gh's itself: that would
    clear a repository's own helper for another host. Read from `/`: a repository's own config is not seen. gh's helper
    there gets the no-token value, and another helper there for one of gh's addresses is emptied with the rest, so the
    host's login answers in its place. A script a helper starts is not read either."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")}
    if extra_dirs:
        env["PATH"] = os.pathsep.join([env.get("PATH", "")] + list(extra_dirs)).strip(os.pathsep)
    try:
        r = subprocess.run(["git", "config", "--null", "--get-regexp", r"^credential(\..+)?\.helper$"],
                           capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL, env=env, cwd="/")
    except FileNotFoundError:
        return None
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        raise GitUnread(type(e).__name__) from e
    if r.returncode not in (0, 1):   # 1: no such key
        raise GitUnread("git config: exit %d" % r.returncode)
    qhelper = ("'" + helper.replace("'", "'\"'\"'") + "'"
               if not helper.replace("/", "").replace("-", "").replace("_", "").replace(".", "").isalnum() else helper)

    def named(m: "re.Match") -> str:
        word = _named_gh(m.group("gh"), env.get("PATH", ""))
        return qhelper + (" " + word if word else "")

    def rw(v: str) -> str:
        if not v.startswith(("!", "/")) or not GH_CRED_RE.search(v):
            return v
        return "!" + GH_CRED_RE.sub(named, v).lstrip("!")

    rows = []
    for row in r.stdout.split("\0"):
        k, _, v = row.partition("\n")
        if row and KEY_SAFE.fullmatch(k) and "\n" not in v and "\r" not in v:
            rows.append((k, v))
        elif v:
            raise GitUnread("a helper, or its address, holds a line break or a blank")
    eff = {}
    for k, v in rows:
        eff[k] = eff.get(k, []) + [v] if v else []
    if any(v.startswith(("!", "/")) and GH_WORD_RE.search(GH_CRED_RE.sub(" ", v)) for vs in eff.values() for v in vs):
        raise GitUnread("a helper runs gh another way than `gh auth git-credential`")
    matched = [k for k, vs in eff.items() if any(rw(v) != v for v in vs)]
    if not matched:
        return None
    entries = []
    if "credential.helper" in matched:
        entries = [("credential.helper", "")] + [(k, rw(v)) for k, v in rows]
        if len(entries) > 1 and entries[1] == entries[0]:
            entries.pop(0)
    else:
        left = [k for k in eff if k != "credential.helper"]
        for first in matched:
            if first not in left:
                continue
            group = [first]
            for k in group:   # grows as it is read: every address that shares one with the group
                group += [o for o in left if o not in group and _cred_urls_overlap(_cred_url(o), _cred_url(k))]
            left = [k for k in left if k not in group]
            chain = []
            for k, v in rows:
                if k == "credential.helper" or k in group:
                    if len(group) == 1 and not v:
                        chain = []
                    else:   # a login-wide helper goes under each address of the group: asked twice at worst
                        chain += [(g, rw(v)) for g in (group if k == "credential.helper" else (k,))]
            entries += [(g, "") for g in group] + chain
    if any(CRED_SECRET_RE.search(v) for _k, v in entries):
        raise GitUnread("a helper has a secret in its own text")
    mark = next(((k, v) for k, v in entries if v and qhelper in v), None)
    return (mark[0], mark[1], entries) if mark else None


def git_cred_env(helper: str) -> list:
    """GIT_CONFIG_* lines to append to the caller's environment for HELPER (idempotent), or []; GitUnread as above."""
    ov = git_cred_overrides(helper, timeout=5)
    if not ov:
        return []
    mark_k, mark_v, entries = ov
    try:
        n = int(os.environ.get("GIT_CONFIG_COUNT") or 0)
    except ValueError:
        n = 0
    if any(os.environ.get("GIT_CONFIG_KEY_%d" % i) == mark_k
           and os.environ.get("GIT_CONFIG_VALUE_%d" % i) == mark_v for i in range(n)):
        return []
    out = []
    for k, rv in entries:
        out += ["GIT_CONFIG_KEY_%d=%s" % (n, k), "GIT_CONFIG_VALUE_%d=%s" % (n, rv)]
        n += 1
    out.append("GIT_CONFIG_COUNT=%d" % n)
    return out


def _cli_fence(argv: list) -> "tuple | None":
    """The fence `claude-rules --core DIR --repo PATH` asks for: OPEN without --core; None when DIR is empty or its
    core will not import (the rules then deny every gh call)."""
    if "--core" not in argv:
        return OPEN
    i = argv.index("--core")
    core = argv[i + 1] if i + 1 < len(argv) else ""
    j = argv.index("--repo") if "--repo" in argv else -1
    repo = argv[j + 1] if 0 <= j < len(argv) - 1 else ""
    if not core:
        return None
    try:
        sys.path.insert(0, core)  # cq: path-load the caller names the core's hooks folder
        import common  # noqa: E402 — the regatta core, at the path the caller found
    except Exception:  # cq: broad-except a core that will not import denies every gh call
        return None
    return gh_fence(common, repo)


if __name__ == "__main__":
    if sys.argv[1:2] == ["claude-rules"]:
        print("\n".join(claude_rules(_cli_fence(sys.argv[2:]))))
    elif sys.argv[1:2] == ["git-cred-env"] and len(sys.argv) == 3:
        try:
            lines = git_cred_env(sys.argv[2])
        except GitUnread as e:
            print("run_gh git-cred-env: git's credential helpers do not read (%s)" % e, file=sys.stderr)
            sys.exit(3)   # a code of its own: dispatch's log tells it from a run_gh that did not run
        if lines:
            print("\n".join(lines))
    else:
        sys.exit("usage: run_gh.py claude-rules [--core DIR --repo PATH] | git-cred-env HELPER")
