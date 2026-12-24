"""The independent environment: implemented by test-env S32, never a fallback to the node."""
import shakedown_runner as R

QUEUE_HOME = "environment"
RED_DESTINATION = "logbook via the controller's bridge"
UNAVAILABLE_REASON = "env target is not implemented until test-env S32"


def run(args, selected, sdir, cli):
    raise R.TargetError(UNAVAILABLE_REASON)
