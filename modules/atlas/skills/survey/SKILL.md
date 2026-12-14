---
name: survey
description: Build or refresh a wiki that documents code in other repositories — readers per area write evidence dossiers, adversarial checkers correct them, writers own disjoint pages, fact-checkers re-derive the claims from the code, fixers apply what holds — through atlas's `survey` workflow, from a `survey.json` kept beside the wiki. Use for "update the wiki", "the wiki is stale", "survey these repos", or "build an engineering wiki for <repos>".
when_to_use: When the owner asks for a code-grounded wiki to be written or brought up to date. It runs a multi-agent workflow (about six agents per area), so only on the owner's word, never on a session's own initiative.
effort: high
argument-hint: "[path to survey.json] [--build] [--areas id,id]"
---

# /survey — a wiki kept true to the code

The session scouts inline; the workflow fans out. The script is
`../../workflows/survey.js` from this skill's base directory — resolve it to an absolute path through
the link (`realpath`), as `Workflow({scriptPath})` wants one. Installed as a plugin, atlas also
offers it by name as `/atlas:survey-run` (named apart from this skill, which a workflow of the same
name would shadow); this skill is still the way to run it, since the workflow cannot read files and
needs the args prepared here. Why it has the shape it has is in the
script's header comment.

## The config: `survey.json`, beside the wiki

One file in the repository that holds the wiki says what the wiki documents and how far each source
was read. `wiki` and `contract` are relative to that repository's root, `clone` (optional) to the
file's folder, and an area's `pages` to the wiki folder itself (`02-architecture/api.md`, never
`wiki/02-…`): the workflow refuses a page written any other way.

```json
{
  "wiki": "wiki",
  "contract": "wiki/CONTRIBUTING.md",
  "rules": "free text the writers obey, e.g. who the founder-facing pages are written for",
  "sample": 12,
  "sources": [
    { "name": "app", "github": "acme/app", "branch": "main", "clone": "../app", "verified": "<sha>" }
  ],
  "areas": [
    { "id": "api", "sources": ["app"], "paths": ["packages/gateway/"], "pages": ["02-architecture/api.md"], "focus": "the HTTP and tool surface" }
  ]
}
```

An area's `paths` are written `<source>/<path>`, as a page's sources footer names them, and a
trailing `/` takes a folder. Every page belongs to exactly one area; the front door and the indexes too, in an `overview`
area whose `paths` are empty. An area is about a dozen pages at most: a writer holds its pages and
dossier in one context.

## Steps

1. **Worktree** in the wiki's repository, as for any write. Read `survey.json`. No file there and
   the owner asked for a wiki → `--build`: scout the repositories (top folders, packages, the docs
   they already have), propose areas — one per repository or subsystem, sixteen at most — write
   the file, and show it before running.
2. **A work folder outside the repository**: `survey-<yyyy-mm-dd>/` in the session's own temporary folder. Dossiers hold facts
   about private code; they never go into the wiki's git.
3. **Each source at its head.** With a clone, `git -C <clone> fetch` then `rev-parse origin/<branch>`
   (the tree and the diff below come from the clone, so it must hold the head); with none, `gh api
   repos/<o>/<r>/commits/<branch> --jq .sha`. Equal to `verified` → the source is
   unchanged: it still gets a tree (its areas' pages may cite it), with `from` equal to `to` and no diff.
   Every source, in the work folder:
   - the tree: `git clone --quiet --shared --no-checkout <clone> <work>/src/<name> && git -C
     <work>/src/<name> checkout --quiet --detach <head>` (and `submodule update --init` where it has
     submodules) — no clone: a `git clone --filter=blob:none` of GitHub into the work folder. Never
     `git archive` or GitHub's tarball: both leave out `export-ignore` paths, often the tests;
   - the change, where the head moved: `git -C <clone> diff <verified> <head> > <work>/diff/<name>.diff`, and the same with
     `--name-status` into `<work>/diff/<name>.changed` — no clone: the same two commands with `-C
     <work>/src/<name>`, the blobless clone, which fetches the blobs it needs. Not `gh api
     …/compare`: it stops at 300 files.
   Agents read these plain directories; they never run git outside the wiki's repository.
4. **Which areas run.** In a refresh, an area runs when one of its sources changed and either a
   changed path falls under its `paths` or one of its pages' sources footer names a changed path.
   Leave tests out of that match (readers grep them as evidence). Changed paths under no area's
   `paths` become one extra area, `unmapped`, with no pages: its
   reader proposes where they go, and the plan gives any new page an owner. `--areas` narrows the
   run by hand. The `overview` area runs whenever any other does: counts travel to the front door.
5. **Say the size, then run.** In chat: the areas that run, and about `6 × areas + 3` agents. Then
   `Workflow({scriptPath, args})` with args:
   `{ mode, wiki, wiki_rel, contract, rules, sample, work, today, sources: [{name, tree, from, to, diff, changed}], areas, run }`
   — `areas` every area of `survey.json` (plus `unmapped` when it runs), so the workflow knows every
   page's owner; `run` the ids of the areas that run; `wiki_rel` the wiki folder as `survey.json`
   names it, which agents copying `git diff` output may prefix a page with. Pages stay relative to the wiki folder; every
   other path is absolute. `from` null and no diff in a build.
6. **If it stops** (an outage, a limit): `Workflow({scriptPath, resumeFromRunId})` with the same
   args, in the same session, after the stopped run has ended. Calls replay from cache only up to the
   first one that failed; it and every call after it run again. A new session cannot resume: it
   starts a fresh run, narrowed with `--areas` to what `lost` names where it can.
7. **After.** The return names what needs the session: every list in `lost` (areas never
   surveyed, verified, written, checked or fixed, a plan that died — its topics are in `plan.topics` —
   and critics or cross-page fixers that died), `plan.orphan_pages`, `plan.orphan_routed`, `uncovered`, each fixer's `refused`, `across.unowned`. Settle the one-line ones inline and list
   the rest. Then, in this order: the repository's own check and any diagram renderer it has; in
   `survey.json`, each source's `verified` moved to the head that was read — only when every area
   on that source whose paths the change reached ran to the end (none narrowed out by `--areas`,
   none in `lost`), `lost.plan` is empty, and each topic from that source's areas in `plan.topics`,
   `plan.orphan_pages` or `plan.orphan_routed` was settled into a page; otherwise it stays, the next
   refresh reads the change again, and the digest says what waits for it; also in `survey.json`,
   each new page added to its owner's `pages` (a page from `unmapped` goes to a named area, its `paths` widened to the page's
   sources, or to a new area); any page that states the heads read (a provenance section) brought to the
   same commits; one commit; and a digest `docs/<topic>-<yyyy-mm-dd>.md` — per area the stale claims
   found and fixed, the new pages, the refusals with their evidence, and what was left marked
   unverified.

## Traps

- **A count copied from the source repository's prose is usually wrong.** The first run found every
  count in one repository's own documents stale, all in the same direction. The workflow's prompts
  say so; a writer who "fixes" a page from a README undoes the survey.
- **The verified date moves only for what was re-derived.** A page touched for one paragraph keeps
  its other claims marked as of their old date — the contract decides how; the writer follows it.
- **A refusal is a result, not a failure.** Fixers that refused wrong corrections, with evidence,
  were the first run's best catch. Report refusals; never re-run a fixer until it agrees.
