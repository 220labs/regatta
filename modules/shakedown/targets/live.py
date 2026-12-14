"""Production's canary: implemented by test-env S15, never a fallback to the node."""
import shakedown_runner as R

QUEUE_HOME = "production"
RED_DESTINATION = "logbook directly"
UNAVAILABLE_REASON = "live target is not implemented until test-env S15"


def run(args, selected, sdir, cli):
    raise R.TargetError(UNAVAILABLE_REASON)
