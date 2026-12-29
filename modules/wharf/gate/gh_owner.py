"""gh with the owner's own login (docs/vendor-github-parity-redo-2026-12-21.md S5, R12): the gh gate (gh.py beside this
file) on the same table and fence, every call with the host's login, a write too.

It runs only in an attended session, by its run record, and only with a mark: checkpoint asks the owner about a text
that is one plain `gh-owner` command and writes `--mark <word>` into it (hooks/owner_mark.py). Reached any other way (a
variable, `eval`, a script, a path, a second time) it refuses."""
import os
import sys

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))   # cq: path-load -I leaves this folder out
    import gh
    sys.exit(gh.main(sys.argv[1:], owner=True))
