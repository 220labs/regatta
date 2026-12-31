"""cli-versions — retain the version read from each live row."""
NEEDS = []
TIMEOUT_MIN = 0
SPENDS = []
TARGETS = ["live"]
WHY_NOT = {"node": "versions belong to the live row inventory", "env": "versions belong to the live row inventory"}


def drive(target, run):
    target.smoke("cli-versions", run)


def expect(truth, run):
    return truth.smoke("cli-versions", run)
