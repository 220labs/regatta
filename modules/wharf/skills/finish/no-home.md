# No regatta home file

Part of the finish skill (`SKILL.md` beside this file). Read when the regatta config dir has no `home` file, so `regatta which <name>` cannot name a tool.

With no home file, wharf's own are named from this skill's base directory, as one
path, never through `cd`: `<this skill's base directory>/../../libexec/pr`,
`<this skill's base directory>/../../bin/review-gate`, `<this skill's base directory>/../../bin/todo-md`, `<this skill's base directory>/../../hooks/carried.py`.
