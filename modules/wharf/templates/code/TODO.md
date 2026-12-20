# TODO — what a fresh session must pick up

Managed by `/todo`. Short by design: 5 is comfortable, 10 is the cap. Done items are
deleted, not ticked. Learnings never live here.

- [check] **Fill in `AGENTS.md`** — the one-paragraph description, the `check` command and the
  session contract. Until `check` exists, no session can prove its work, and no branch
  lands: the repo starts at `"autofinish": "all"`, but `.github/workflows/check.yml` fails on
  purpose while its `check` step is the unfilled placeholder, and `main` requires that
  check. Put the same command here and there.
