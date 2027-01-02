"""Placement-policy compatibility for separately installed, unpinned regatta cores."""


def refusal(core, repo, host=None, reg=None):
    """No matching key keeps legacy placement; an older core cannot judge a configured key.
    REG: a registry the caller has read, so one judgement takes one read."""
    judge = getattr(core, "shared_builders_refusal", None)
    if judge is not None:
        return judge(str(repo), host, reg)
    torn = None
    if reg is None:
        reg, torn = core.read_registry()
    if torn:
        return "shared_builders cannot be judged because the scope registry does not read."
    for name, sc in ((reg or {}).get("scopes") or {}).items():
        if (isinstance(sc, dict) and "shared_builders" in sc
                and core.scope_of_repo(str(repo), reg={"scopes": {name: sc}})[0]):
            return "shared_builders cannot be judged by the installed regatta core; update the core."
    return None
