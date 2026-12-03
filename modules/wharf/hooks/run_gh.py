#!/usr/bin/env python3
"""What a dispatched Claude run may not do with GitHub's CLI: its launch-time deny rules.

    python3 run_gh.py claude-rules [--core DIR --repo PATH]
        Claude's deny rules, one a line (wharf-runs' dispatch appends them to its `denied=(…)`); with --core, the
        regatta core's hooks folder, the confidential fence for a run in PATH is added (gh_fence), and a core that
        will not import, or a registry that will not read, gives the one rule that denies every gh call

Why (the owner, 2026-11-25: "let yard runs use gh"): dispatch denied every `gh` call, `Bash(gh:*)`, from 2026-10-04
(the overlay's docs/record/run-seed-permissions-2026-10-04.md, D2), a habit guard against a run merging or readying
its own work. That also refused the reads a build needs: whether its PR is open, its CI's verdict, a design doc on
another repository's branch. Two builds on 2026-11-24 had every `gh` call refused. So a Claude run is no longer
denied a read: a PR (view, list, checks, diff, status), CI runs (view, list, watch), issues (view, list), search, and
`gh api` with no method and no body. No rule approves one either: dispatch's allow list has no gh entry and the run's
mode is auto, so Claude Code's classifier still judges each read.

One road (docs/runs-gh-split-2026-12-01.md S1): Claude Code reads these rules; a Codex or Antigravity run never
receives them, and checkpoint's `vendor_denied`, its own copy of dispatch's list (its suite checks it against
dispatch's literal line), still denies it every gh call, as before.
Step 2 of that design opens a vendor run's plain gh read through lists kept here.

Its own PR's writes (create, edit, comment) stay denied: each breaks the landing in normal use (runs-gh-reads' build
review, 2026-11-25). A `gh pr create` without `--draft` opens a ready `claude/*` PR, which automerge.yml merges once
`check` passes, with no /finish; a body put on with `gh pr edit --body-file` replaces the hold notes and the mark
`bin/check --ci` wrote there, so `pr ready` reads the `hold` label as the owner's and never lifts it; a new title
without `WIP:`, or a comment after the run's last commit, makes autofinish's sweep skip the branch for good. The
checkpoint hook and `bin/check --ci` open the run's PR, as a held draft. Letting a run put its own body on needs a
verb that keeps those marks and the title (TODO.md [run-pr-body]).

The list is a deny-list (`DENIED` and the rest of `claude_rules()`): what it lacks goes to the classifier. Each text is
spelled three ways, the command's start, after a space (`env X=1 gh …`, `cd x && gh …`) and after a slash
(`/opt/homebrew/bin/gh …`), a plain verb ending at a word's end (`_spell`). Claude Code collapses repeated blanks and
reads the quote-stripped words too (read in its bundle, 2.1.332 and 2.1.333), so `gh  pr merge` and `"gh" pr merge`
meet the rules. Known over-denies, each a read refused: every `-X`/`--method` (GET is the default, so a read never
needs the flag), every `-f`/`-F` after `gh api` (which a graphql query rides on: read through `gh pr view --json` and
REST), any later ` -f`/` -F` on the line (`| grep -F`, `&& rm -f x`: a wildcard rule is tested against the whole
line), every `-i` cluster that could carry a method or a body (`-iX`, `-if`, `-iF`, any `-ii`; a plain `-i` and a
later `| grep -i` pass), a flag before the verb (`gh -R o/r pr view` is written `gh pr view -R o/r`), `gh --version`,
and text naming a denied verb after a space (a commit message saying "gh pr merge": write it with `-F`). Known
gaps, left to the classifier: an unlisted verb (an extension, an alias, a verb gh adds later), an expansion in the
verb path (`V=merge; gh pr $V 12`, `gh pr {merge,} 12`, `gh pr $(echo merge) 12`, `xargs gh api`), and the short
`-w` for --web (`gh run list -w` names a workflow).

The confidential fence (runs-gh-fence D1-A, docs/runs-gh-fence-2026-11-25.md): who may read a repository on GitHub
is the gh login's token, not the disk, so the fence for gh is drawn from the registry, never from what is cloned
here. `gh_fence()` reads it once: for each confidential scope the run is not in (a run inside one keeps its own
scope's, as dispatch's path fence does), the GitHub slug (the registry's `github`) of each repository it lists. Where
any such scope exists, the rules deny a gh or git command whose text names one of those slugs, as the registry
writes it and in lower case (git too: gh reads its repository from the checkout's remotes, so a `git remote add
upstream <its URL>` would let a slug-free `gh pr list` read it), `{owner}/<name>` and `:owner/<name>` (gh api fills
the owner from the remote), `GH_REPO`, `gh search`, `gh status` (activity across every subscribed repository), `gh
api` outside `repos/` (FENCED_API, as wildcards: Claude Code reads a `:*` rule as the text and a space), every `gh
api` whose first word is a flag or a URL in any case, a segment of dots alone (GitHub routes `repos/../notifications`
as `notifications`), and any `%` where a slug or an endpoint is read (GitHub decodes `hidden-k%62`). The roads that
name no slug are denied in their plain spellings too (the split's probe 17, and its review's scratch probe):
`{branch}` and `:branch` in a `gh api` endpoint (gh fills it from the checked-out branch, which can be named after a
confidential repository), git's `remote.<name>.gh-resolved` key (gh's base repository, which `git remote -v` never
prints), `--search`/`-S` on `pr list` and `issue list` (gh joins the text to its query unescaped, so `user:acme ) OR
( x` searches a whole owner), git's url rewrite (`insteadOf` or `pushInsteadOf` in git's config, `GIT_CONFIG_*` on a
gh line), which makes a remote read as a confidential one with no slug written whole, a `%` in a git command that
sets a remote (`remote`, `config`, `clone`, or a line naming github.com), and a `gh api` endpoint that starts with `.`
or `//`. A registry that will not read is no
fence: every gh call is denied by the one rule, `Bash(gh:*)`, as before 2026-11-25. A confidential repository with no
`github` in the registry has no slug to judge, and only the repo-wide denies above keep it. Left to the classifier:
a slug in another case, in a variable or a file, a relative `cd` into a fenced checkout and then a slug-free gh
call (the path fence's rules need the `projects/<key>` text), an expansion in a slug (`acme/hidden-k{b..b}`, an escape inside
`$'…'`; the split's line on what only expansion shows), a renamed repository's old slug, a short `-dS` cluster, a git
config key in another case, a writer of `.git/config` other than git, and a top-level `gh api` endpoint FENCED_API
does not list (a deny rule cannot say "not `repos/`"). Fenced over-denies, each failing closed: an open repository
whose slug holds a confidential one (`acme/kb-public` beside `acme/kb`: a slug rule is a substring), a `git config`
line with any later `%` (`git config user.email && date +%s`), a git line whose message says config, remote, clone
or github.com and then a `%` (commit with `-F`), a `GIT_CONFIG_*` line holding `gh ` inside a word (`high level`), and
any line naming `insteadOf`, `gh-resolved` or
`GH_REPO=`, a grep for them included (each a whole-line rule).

These are habit guards, as the rest of dispatch's list is: a wrapper or an alias the login already has passes them,
and the pre-push hook and branch protection are the walls.
"""
import re
import sys

# Claude's deny-list: a verb path after `gh`, each with gh 2.x's aliases (from its man pages' ALIASES sections).
DENIED = (
    ("pr", "merge"), ("pr", "ready"), ("pr", "close"), ("pr", "reopen"), ("pr", "review"),
    ("pr", "update-branch"), ("pr", "lock"), ("pr", "unlock"), ("pr", "revert"),
    ("pr", "create"), ("pr", "new"), ("pr", "edit"), ("pr", "comment"),
    ("run", "rerun"), ("run", "cancel"), ("run", "delete"), ("run", "download"),
    ("repo",), ("release",), ("secret",), ("variable",), ("workflow",), ("label",), ("cache",), ("project",),
    ("codespace",), ("cs",), ("gist",), ("browse",), ("agent-task",), ("agent-tasks",), ("agent",), ("agents",),
    ("skill",), ("skills",), ("discussion",), ("event",), ("copilot",), ("preview",),
    ("pr", "checkout"), ("pr", "co"), ("co",),
    ("auth",), ("alias",), ("extension",), ("extensions",), ("ext",), ("config",), ("ssh-key",), ("gpg-key",),
)
ISSUE_VERBS = ("create", "new", "edit", "close", "reopen", "delete", "comment", "transfer", "pin", "unpin", "lock",
               "unlock", "develop", "status", "artifact")
# A flag before the verb path hides it from a text rule: these starts are denied (`gh -R o/r pr view` is written
# `gh pr view -R o/r`).
FLAG_FIRST = ("gh -*", "gh pr -*", "gh issue -*", "gh run -*")
# `gh api`: a method flag, or a body. A graphql query rides on `-f`, so every graphql call is denied with it.
API_METHOD = ("-X", "--method")
API_BODY = ("-f", "-F", "--field", "--raw-field")
API_INPUT = "--input"
# the confidential fence: what reaches any repository the token does, denied where a fence is drawn
FENCED_VERBS = (("search",), ("status",))   # `gh status`: activity across every subscribed repository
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


def gh_fence(common: object, repo: str) -> "tuple | None":
    """(fenced, slugs) for a run in REPO, from one read of the registry through the regatta core's COMMON: fenced when
    a confidential scope exists that the run is not in, slugs the `owner/name` of each repository such a scope lists
    (scope_of_repo's rule per scope, as dispatch's path fence). None when it cannot tell (a torn registry, a crash):
    the caller then denies every gh call. No registry file is no scope (OPEN), as every fence reads it."""
    try:
        reg, torn = common.read_registry()
        if torn:
            return None
        # one read decides scopes and slugs alike: with no file, reg=None would make confidential_scopes read it
        # again, and a file written between the two reads fenced the run with no slug (the landing review)
        conf = common.confidential_scopes(reg=reg if reg is not None else {})
        repos = (reg or {}).get("repos") or {}
        mykey = common.repo_key(str(repo)) if repo else None
        fenced, slugs = False, set()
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
        return fenced, frozenset(slugs)
    except Exception:  # cq: broad-except a fence that cannot be read denies every gh call
        return None


def claude_rules(fence: "tuple | None" = OPEN) -> list:
    """Claude's deny rules for the whole list, in a fixed order; FENCE as gh_fence() gives it (None: every gh call)."""
    if fence is None:
        return ["Bash(%s)" % w for w in WHOLE]
    texts = ["gh " + " ".join(p) for p in DENIED]
    texts += ["gh issue " + v for v in ISSUE_VERBS]
    texts += list(FLAG_FIRST)
    texts += ["gh api* " + f for f in API_METHOD + API_BODY + (API_INPUT,)]
    # a cluster: pflag reads each `-i`, then the rest (`-iX`, `-iif`; `-ii` covers every repeated one)
    texts += ["gh api* -i" + c for c in ("X", "f", "F", "i")]
    texts.append("gh api graphql*mutation")
    texts.append("gh *--web")
    fenced, slugs = fence
    if fenced:
        texts += ["gh " + " ".join(p) for p in FENCED_VERBS]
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
    rules = [r for t in texts for r in _spell(t)]
    if fenced:
        # after the stopped branch's list, kept in its order (the split's R6): GH_REPO first, then the no-slug roads
        rules.append("Bash(%s)" % FENCED_WHOLE[0])
        rules += [r for t in FENCED_NO_SLUG for r in _spell(t)]
        rules += ["Bash(%s)" % w for w in FENCED_WHOLE[1:]]
        rules += [r for t in FENCED_LATE for r in _spell(t)]
    return rules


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
    else:
        sys.exit("usage: run_gh.py claude-rules [--core DIR --repo PATH]")
