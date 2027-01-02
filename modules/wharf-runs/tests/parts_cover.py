#!/usr/bin/env python3
"""A shell suite run in parts loses no case and runs none twice (ci-shard-split, 2026-12-22), read without running one.

    python3 parts_cover.py SUITE.sh TEST_<SUITE>_PART N

SUITE.sh keeps its cases in sections, `if part_on K; then` to `fi   # part K` at the start of a line, and names its part
in the variable (test_queue.sh). This reads the sections and asks the suite's own `part_on` which of them each part k/N
runs. Refused: a case (a check, has, hasnt, lacks or wsays, or a tests/ script started) outside every section, which every part would
run; a part asked for anywhere but the header and those guards, as an indented `if part_on 1` inside section 2, whose
cases no part runs; a section that runs in no part or in two; one left open or closed under another number; and one bash
does not parse by itself, whose `fi` is then not its own. The last line printed counts the cases of each part and the
whole. Run by test_shards.sh, and by keel's shards.sh on test_lookout; test_dispatch's replayed sections are another form."""
import re
import subprocess
import sys

OPEN = re.compile(r"if part_on ([0-9]+); then$")
CLOSE = re.compile(r"fi   # part ([0-9]+)$")
# a line that asserts or starts a suite of its own; a helper's definition (`has() {`) is neither
CASE = re.compile(r'\s*(?:check|has|hasnt|lacks|wsays) |(?:python3|bash) "\$\(dirname "\$0"\)/')
PARTS = re.compile(r"\b(?:part_on|PART_K|PART_N)\b")   # the header's own names


def sections(lines):
    """[(number, first line, last line)] by index, the guards aside; exits on a guard that does not pair."""
    out, at = [], None
    for i, line in enumerate(lines):
        o, c = OPEN.match(line), CLOSE.match(line)
        if o:
            if at:
                sys.exit("line %d: section %d not closed before the next opens" % (at[1], at[0]))
            at = (int(o.group(1)), i + 1)
        elif c:
            if not at or at[0] != int(c.group(1)):
                sys.exit("line %d: closes section %s, which is not open" % (i + 1, c.group(1)))
            out.append((at[0], at[1], i))
            at = None
    if at:
        sys.exit("line %d: section %d not closed" % (at[1], at[0]))
    return out


def ran(block, var, part, numbers):
    """The section numbers the suite's own part_on answers yes to under PART (empty: the whole suite)."""
    ask = block + "\nfor n in %s; do if part_on $n; then echo $n; fi; done" % " ".join(map(str, numbers))
    # A noninteractive bash can still read the host's bashrc and complain about an unset PS1 under -u.
    r = subprocess.run(["bash", "--norc", "-uc", ask], env={"PATH": "/usr/bin:/bin", var: part},
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if r.returncode or r.stderr:
        sys.exit("part_on under %s=%s: exit %d %s%s" % (var, part, r.returncode, r.stdout, r.stderr))
    return [int(n) for n in r.stdout.split()]


def main(path, var, n):
    lines = open(path, encoding="utf-8").read().split("\n")
    found = sections(lines)
    m = re.search(r"^PART_K=0;.*?^part_on\(\).*?$", "\n".join(lines), re.M | re.S)
    if not found or not m:
        sys.exit("%s has no sections, or no part_on" % path)
    text = "\n".join(lines)
    header = range(text[:m.start()].count("\n"), text[:m.end()].count("\n") + 1)
    for i, line in enumerate(lines):
        if PARTS.search(line) and not line.lstrip().startswith("#") and i not in header and not OPEN.match(line):
            sys.exit("line %d: a part asked for outside the header and the sections' guards: %s" % (i + 1, line[:120]))
    held = {i for _, a, b in found for i in range(a, b)}
    cases = {i for i, line in enumerate(lines) if CASE.match(line)}
    stray = sorted(cases - held)
    if stray:
        sys.exit("line %d: a case outside every section: %s" % (stray[0] + 1, lines[stray[0]][:120]))
    for k, a, b in found:
        r = subprocess.run(["bash", "-n"], input="\n".join(lines[a:b]) + "\n", capture_output=True, text=True)
        if r.returncode or r.stderr:
            sys.exit("line %d: section %d does not parse by itself: %s" % (a, k, r.stderr.strip()))
    numbers = sorted({k for k, _, _ in found})
    if ran(m.group(0), var, "", numbers) != numbers:
        sys.exit("unset, %s does not run every section" % var)
    by = [ran(m.group(0), var, "%d/%d" % (k, n), numbers) for k in range(1, n + 1)]
    for s in numbers:
        times = sum(s in part for part in by)
        if times != 1:
            sys.exit("section %d runs in %d of the %d parts, not in one" % (s, times, n))
    counts = [sum(len(cases & set(range(a, b))) for k, a, b in found if k in part) for part in by]
    if sum(counts) != len(cases):
        sys.exit("the parts hold %s cases, the whole %d" % (counts, len(cases)))
    print("%d sections, %s cases, %d whole: none lost, none twice" % (len(found), " + ".join(map(str, counts)), len(cases)))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]))
