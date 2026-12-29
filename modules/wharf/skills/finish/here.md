# /finish --here

Part of the finish skill (`SKILL.md` beside this file). Read when the arguments carry `--here`, or a context line from `hooks/cold_prompt.py` hands this `/finish` to the launcher.

**`--here`** (autofinish E7): runs `/finish` in this session. Without it, `hooks/cold_prompt.py`
hands every typed `/finish` in a `claude/*` worktree to the launcher: a cold or Fable session's at once, blocking the prompt with where it runs; a warm one's
through a context line that asks this session to commit its commit summary and then run the
launcher itself — follow that line, not these phases, unless the launcher refuses. With `--here`,
nothing differs from a plain `/finish`.
