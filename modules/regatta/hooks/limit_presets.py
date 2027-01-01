"""Presets are write recipes, never a source read by a limit's consumer.

The overhead ROI design's seven-key recipes (the audit share joined in S8); all keys and readers must exist before
the first write. Keep this on a gated code path along with the limits writer.
"""


def overhead(rounds: tuple, road: str, bar: str = "code", action: str = "fix-and-land", one: int = 100,
             audit: int = 20) -> dict:
    return {
        "wharf-runs/build-review-rounds": "docs=0," + ",".join(
            "%s=%s" % (band, value) for band, value in zip(("lt100", "lt300", "lt1000", "ge1000"), rounds)),
        "wharf-runs/build-review-narrow": "on",
        "wharf-runs/build-review-bar": bar,
        "wharf-runs/build-review-cap-action": action,
        # the audit share (overhead-roi S8) before landing-road, so an interrupted run never sets the yard ahead of its
        # sample; a host unread or unreached for one key is named (exit 3) and may still take later keys; a fifth of covered clean loops keep the finish's whole review, thorough reviews every landing
        "wharf-runs/landing-audit": str(audit),
        "wharf-runs/landing-road": ",".join(
            "%s=%s" % (band, road) for band in ("docs", "lt100", "lt300", "lt1000", "ge1000")),
        "wharf/review-tiers": "one=%s,xhigh=1000" % one,
    }


PRESETS = {"overhead": {
    "lean": overhead((1, 1, 1, 1), "yard"),
    "standard": overhead((1, 2, 2, 2), "yard"),
    "thorough": overhead((2, 3, 3, 3), "finish", "any", "stop", 50, 100),
}}
