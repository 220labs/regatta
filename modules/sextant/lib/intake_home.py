"""Which Mac files the ideas, for `sparks`: the home of the registry's role `intake` (the core's role_host), and where no
line names it the ideas config's `host`, as before. Every function takes the core module."""


def named(common):
    """{home} where a line names the role and reads here, else None: the configs' hosts decide."""
    home = common.role_host("intake")[1]
    return {home} if home else None


def closed(common):
    """Why the role is closed here (its line may be an old one, or does not read), or None."""
    verdict, _home, line = common.role_host("intake")
    return line if verdict == "closed" else None


def elsewhere(common, host, stamp, unrouted=False):
    """Whether this pass is another Mac's: a standby, a host on no list and one the role is closed on leave it with one
    line a day in the log (STAMP, sparks' own); where no line names the role the config's HOST decides, silently.
    A config that names no HOST is never one: its inbox is this Mac's own (an own meeting's notes, dropped here by
    `navigate stop`), so no other host could file it, whichever holds the role. An inbox several Macs see
    names its HOST. UNROUTED: the config routes and its registry does not read; with no HOST its notes wait too, since one
    filed now would never be routed."""
    if not host:
        if unrouted:
            stamp("the registry cannot be read, so no note could be routed — the inbox waits for it", once="registry")
        return unrouted
    verdict, _home, line = common.role_host("intake")
    if verdict in (None, "run"):
        return not verdict and host.lower() != common.host_name()
    stamp(line, once="role-" + verdict)
    return True
