# A Remote Control host's slot

Part of the finish skill (`SKILL.md` beside this file). Read when `$CLAUDE_CODE_ENTRYPOINT` is `sdk-cli`.

**A Remote Control host's session keeps its slot until it ends** (D8, 2026-09-25): a host has a
fixed capacity, nothing in Claude Code ends an idle session, and the other Mac's home-repo host sat at
4/4 for two days on finished ones. When `$CLAUDE_CODE_ENTRYPOINT` is `sdk-cli` (how a host
starts its sessions), the line just above the closing line names the slot, with this
session's `$CLAUDE_CODE_SESSION_ID` cut to 8 characters and only the command for the machine
it runs on — the other Mac: `Slot: the hourly reaper ends this session after 12 h idle; to free it
now, from the laptop: ssh <its alias> <its rc-hosts> --end
<id8>`; the laptop: `… to free it now: <rc-hosts' absolute path> --end
<id8>`. That line is information, not a manual step owed, so it does not change which closing
line applies. Never run it from here: the session is still busy until its turn ends, and
ending a session is the owner's act.
