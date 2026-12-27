"""Whether this host is the desk's, for `ops`: the registry's role `desk` (the core's role_host), and where no line names
it the config key `lighthouse/ops-host`. Every function takes the core module; bin/ops says each verb's line."""
import sys


def ops_host(common):
    """(0, None) on the desk's host; (3, why) on another host, a standby of the role included; (4, why) when neither the
    line nor the key can say or the role is closed here: the desk is then off, as ci-provider's --apply reads it."""
    verdict, _home, line = common.role_host("desk")
    if verdict:
        return {"run": 0, "closed": 4}.get(verdict, 3), line or None
    lines, why = common.config_read("lighthouse/ops-host")
    if why:
        return 4, "lighthouse/ops-host cannot be read (%s)" % why
    if not lines:
        return 4, "lighthouse/ops-host names no host: the desk is off"
    if len(lines) > 1:
        return 4, "lighthouse/ops-host names one host, and it has %d lines" % len(lines)
    if lines[0].lower() != common.host_name():
        return 3, "this host is %s, not lighthouse/ops-host's %s: the desk runs there only" % (common.host_name(), lines[0])
    return 0, None


def gate(common, refusal, host):
    """(None, None) where a desk pass may run; (0, line) where the registry gives the desk another home, so this host's
    loaded job stands down with one line; (2, why) refused: REFUSAL (a session, no desk marker), or HOST, ops_host's
    answer, names another host or none."""
    if refusal:
        return 2, refusal
    verdict, _home, line = common.role_host("desk")
    if verdict in ("standby", "skip"):
        return 0, line
    return (2, host[1]) if host[1] else (None, None)


def stands_off(verb, code, why):
    """The exit `ops VERB` owes where its pass may not run here, its line said; None where it may (gate's answer)."""
    if code is not None:
        print("ops %s: %s" % (verb, why), file=sys.stderr if code else sys.stdout)
    return code
