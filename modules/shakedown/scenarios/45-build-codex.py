"""build-codex — seed and start a build, then read what landed through the target."""
NEEDS = []
TIMEOUT_MIN = 100
SPENDS = ["codex"]
TARGETS = ["node", "live", "env"]


def drive(target, run):
    target.seed_build("codex", run)
    target.start_build("codex", run)


def expect(truth, run):
    return truth.landed("codex", run)
