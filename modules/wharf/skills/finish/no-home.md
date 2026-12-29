# Where the tools are, and no regatta home file

Part of the finish skill (`SKILL.md` beside this file). Read when the regatta config dir has no `home` file, so `regatta which <name>` cannot name a tool. Its first part is the whole of what `SKILL.md`'s "Where the tools are" keeps in short.

**Where the tools are.** A bare tool name in a command below (`pickup`, `keel`, `check`,
`autofinish-run`, `rc-hosts`, `paste-paths`, `owed`, `knowledge-commit`, `pr`, `review-gate`,
`todo-md`, `build-review`, `carried.py`, `dispatch`) is a path: the peer module's file in the regatta checkout, which `regatta which
<name>` prints (`regatta` is the core's `bin/regatta`: `<home>/modules/regatta/bin/regatta`,
where `<home>` is the first line of the regatta config dir's `home` file; on PATH in a plugin
install).
The closing lines below are written `<OWNER>, …`: `<OWNER>` is the
core's `regatta/owner`, upper-cased (`regatta check` shows the key); with none, a line starts
at its second word. "The other Mac" is any host but the laptop the config dir's
`regatta/laptop` names (`scutil --get LocalHostName`, lower-cased, says which this is; `hostname -s` off a Mac).

## With no home file

With no home file, wharf's own are named from this skill's base directory, as one
path, never through `cd`: `<this skill's base directory>/../../libexec/pr`,
`<this skill's base directory>/../../bin/review-gate`, `<this skill's base directory>/../../bin/todo-md`, `<this skill's base directory>/../../hooks/carried.py`.
