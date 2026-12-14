"""build-agy — seed and start a build, then read what landed through the target."""
NEEDS = []
TIMEOUT_MIN = 100
SPENDS = ["agy"]
TARGETS = ["node", "live", "env"]


def drive(target, run):
    target.seed_build("agy", run)
    target.start_build("agy", run)


def expect(truth, run):
    return truth.landed("agy", run)
