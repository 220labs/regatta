# modules/atlas — knowledge with three lifecycles

Read `README.md` first: it is the chart. For an agent:

- The vault, the layer and the overlay are found by `lib/atlaslib.py` alone (the config dir's
  `atlas/vault`, `atlas/layer` and `regatta/overlay`, their env overrides); never a literal path
  to any of them, in code or in a skill.
- A hook here never costs a session: `bulletin.py`, `vault_commit.py` and `memory_links.py` exit 0 with one
  line on any failure, the core missing or a key missing included. The bulletin reads the config
  dir directly so a core that cannot load does not take it down.
- A peer (keel, wharf) only through `atlaslib.tool()` → `common.tool()`, with the fallback
  README's table names, and a case for each side in `tests/atlas.sh`.
- A skill reaches its tools as `../../bin/<tool>` or `../../hooks/<hook>` from its base
  directory, as one path: a skill linked in by hand resolves through the link, `cd` would not.
- `layer-check` needs comparison history for its ratchet and freezes. CI must provide a readable
  base and its merge-base with HEAD; absent history is an error, never a passing skipped check.
  Git discovery failures are errors too; only Git's confirmed non-repository diagnostic selects local policy.
  Its regression cases live in `tests/layer-check.sh`.
- check: `bash modules/atlas/tests/check.sh`.
- Claude Code's login folder is keyed by a slug (`common.project_slug`), not a path: `acme/web` and
  `acme-web` share one, and a case-insensitive volume folds `Acme` with `acme`. A guard over "whose
  folder is this" compares slugs as knowledge-home's `fold()` does (casefolded only where a login dir's
  `projects` folder folds case) and walks the projects folder for clones the registry lacks; a scope's glob is fnmatch, whose `*` crosses `/`, so never expand it with pathlib's glob
  (memory-links' landing review, rounds 1-3, 2026-11-11).
