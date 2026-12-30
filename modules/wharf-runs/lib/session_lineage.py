"""Optional launcher metadata across unpinned core/plugin versions.

Only the core validates launcher values. With an older core, clear inherited
identity and lineage and let the session start without launcher metadata.
"""
import os

# The standalone adapters' reset keys: older cores have no caller table.
CALLER_KEYS = ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "CODEX_SESSION_ID",
               "AGY_SESSION_ID", "ANTIGRAVITY_CONVERSATION_ID", "GEMINI_SESSION_ID")


def caller_ids(core):
    return getattr(core, "SESSION_CALLER_IDS", ())


def caller_keys(core):
    return tuple(key for _, key in caller_ids(core)) or CALLER_KEYS


def launched_by(core, harness, sid, **kwargs):
    helper = getattr(core, "session_launched_by", None)
    return helper(harness, sid, **kwargs) if helper else ""


def scope_crossing(core, root, here, *sids):
    """The core's scope_crossing: "" where a caller at HERE sends nothing out of a confidential scope into ROOT. An older
    core has the readers and not the rule: judged here by the same one, since pickup's seeds need it there too."""
    helper = getattr(core, "scope_crossing", None)
    if helper:
        return helper(root, here, *sids)
    reg, torn = core.read_registry()
    if torn:
        return "torn"
    if not core.confidential_scopes(reg=reg or {}):
        return ""
    cwds = [d for sid in (sids or (None,)) for d in core.caller_dirs(str(here), sid)]
    cs, _, rs, split = core.caller_and_target(core.scope_resolver(reg), cwds, str(root))
    return (split or ("" if cs <= rs else "out")) if cs else ""


def vendor_unplaced(core, root, launcher):
    """The core's vendor_unplaced; an older core cannot place a vendor's session at all."""
    helper = getattr(core, "vendor_unplaced", None)
    return helper(root, launcher) if helper else bool(launcher) and not launcher.startswith("claude-code:")


def finish_crossing(core, root, *sids):
    """scope_crossing from this process's folder, for a finish's launcher: "gone" where that folder was removed, since
    optional metadata never stops a landing."""
    try:
        here = os.getcwd()
    except OSError:
        return "gone"
    return scope_crossing(core, root, here, *sids)


def discard_unsupported(core, fields, key):
    """A queue on an older core drops optional lineage before judging or starting an entry."""
    if not getattr(core, "session_launch_env", None) and isinstance(fields, dict):
        fields.pop(key, None)


def launch_env(core, base, **kwargs):
    helper = getattr(core, "session_launch_env", None)
    if helper:
        return helper(base, **kwargs)
    drop = set(caller_keys(core)) | {"SESSIONPIPE_LAUNCHED_BY", "DISPATCH_LAUNCHED_BY"}
    return {key: value for key, value in base.items() if key not in drop}
