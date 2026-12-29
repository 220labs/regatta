# The waiting line, the marks and their gate

Part of the finish skill (`SKILL.md` beside this file). Read before a turn of this run ends while its own work runs on (the reviewers, the check), and for how the closing lines are marked and enforced. The two DONE lines themselves stay in `SKILL.md`, "The closing line".

A turn that ends while its own work runs on — the reviewers, the check — asks the owner nothing and
ends `⏳ <OWNER>, THIS SESSION IS WAITING FOR SOMETHING — <what it waits on, in one line>`.
Each line opens with its mark and a space — ✅ closeable, ⏳ work goes on without the owner, 🛑 the
owner owes the next move (`hooks/common.py`'s `MARKS`) — so a panel of sessions reads at a glance.
Enforced, not described: `bin/paste-paths --stop-hook` blocks a `/finish` reply once when it
reports a launch (`Shipped:`, or the `finishing` marker touched this turn) and its last line
is not one of these, or when anything but links follows a closing line; the table is
`hooks/common.py`'s `CLOSING`.
