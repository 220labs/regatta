"""build-claude — seed and start a build, then read what landed through the target."""
NEEDS = []
TIMEOUT_MIN = 100
SPENDS = ["claude"]
TARGETS = ["node", "live", "env"]


def drive(target, run):
    target.seed_build("claude", run)
    target.start_build("claude", run)


def expect(truth, run):
    return truth.landed("claude", run)
