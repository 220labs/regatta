"""builder-check — read each live row's setup and its start floor."""
NEEDS = []
TIMEOUT_MIN = 0
SPENDS = []
TARGETS = ["live"]
WHY_NOT = {"node": "guest install smoke covers setup", "env": "environment setup has its own verdict"}


def drive(target, run):
    target.smoke("builder-check", run)


def expect(truth, run):
    return truth.smoke("builder-check", run)
