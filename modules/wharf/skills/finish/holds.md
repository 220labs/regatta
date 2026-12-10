# Holds on the pull request

Part of the finish skill (`SKILL.md` beside this file). Read at step 11.2 when the PR was ready before this push (a re-landing) or carries a `hold` or `lander-hold` label; its step 11.3 part says what `pr ready` releases.

## Step 11.2

For an already-ready PR without a hold
(a re-landing), run `pr hold` before pushing: check_ci.py's hold protocol through the
token, as an unattended run may not call `gh` (its marker, `common.CI_HOLD_NOTE`, the
label). A hold already present without the ownership note is the owner's: `pr hold`
keeps it and claims nothing.
If `pr hold` exits non-zero on a ready PR, stop before pushing.

## Step 11.3

`pr ready` releases only a tool-owned hold: read check_ci.py's marker and its ownership note
from the existing PR body, never treat `MARK` alone as ownership. `pr ready` carries
that ownership through the report edit and spends it once.
A `lander-hold` (the lander's brake while its road's session, this one, pushes onto a
ready PR: stuck-ships S5) comes off here for any reason, with its record in this
Mac's `lander.json`; `--hold` then leaves the owner's `hold` on, which no later ready removes.
