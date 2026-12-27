#!/usr/bin/env python3
"""voidgate — did a bench run measure what it set out to measure? Run before any owner scoring.

    python3 voidgate.py RUN_DIR [--results FILE] [--json] [--no-report]   (also `bench void-check`)

Why (the owner, 2026-11-10, on a small bench of the principal path): a run that handed two blinded design pairs to
score, after its own record showed the protocol's distinguishing part (the council) had produced nothing in any case
and one pair's blinding had failed, was inaccurate, unhelpful and a waste of tokens: stop instead. A rule in a
session's memory already said so; this is the mechanism, so whoever runs the next bench, a run whose premise failed
reaches no scoring. Every check reads the run's own files, never a session's word about them.

The run's record, in RUN_DIR (every file but the first optional; a check whose files are absent does not apply):
  results.jsonl       one row per run started: `case` (or a builder task's `task`), `protocol` (or `arm`), `rep`,
                      `kind`, `ended`, `void` (the bench's own isolation rule), `cost_list`, and where a council ran
                      `council` (a design: the principal verb's record) or `council_review` (a build: each round's arms)
  plan.json           the scored runs: [case file, kind, protocol, rep] or a builder plan's [task file, arm, rep];
                      without it every row is scored
  gate.json           {"council": [protocol, ...]}: protocols whose distinguishing part is the council, written by the
                      bench with its plan, so a council that never started is caught too; owed whenever a row
                      carries a design's `council` record (else a `record` reason: the rows alone cannot tell a
                      control's empty record from a council that never started); beside it always each protocol with
                      a row whose council ran or that carries a `council_review` (a declaration adds, never removes)
  designs/raw/<case>-<protocol>-r<rep>/doc.md.txt    each design as written, and its folder/council/state.json[.txt]
  designs/blind/<case>/<label>.md                    the blinded copies the owner would score
  key/blind-key.json  {"cases": {case: {label: {"protocol": p, "rep": n (optional)}}}}: which run wrote which copy
  blind.py            the bench's blinding script: its PROCESS and DRAFT patterns are its own refusal, run again here

The run is void when any of these holds (each a reason with what it needs):
  council   a council protocol's distinguishing part produced nothing in every case of a kind: no arm's paper
            reached the synthesis (a design: the principal record's `labels.papers` is empty, or there is no
            record), no arm of any round answered (a build's council review)
  blinding  a blinded copy still names how it was made: a line blind.py's PROCESS or DRAFT matches, text blind.py's
            normalise would still rewrite (a copy it made is a fixed point of it), or a line the blinding changed
            that names an earlier version of itself (SELF_REF: the 2026-11-09 copy's "first version" swap passed
            blind.py's own refusal); copies with no blind.py that loads and holds PROCESS and DRAFT (the bench's own
            refusal cannot be run again); copies of one case holding unlike counts of blind.py's MARK line; a
            file beside the copies (a strip log, a key; dot-files aside); copies without a key, or a key without
            copies
  half-void more than half of a protocol's scored rows of one kind are void by the bench's own rule
  pairs     a scored pair whose sides did not run the protocols the key names: a keyed side with no scored row, a
            row that did not end `success`, wrote no doc or is void, a side of a council protocol whose council produced
            nothing in that case, two sides keyed to one protocol, a copy whose text is not
            drawn from its keyed side's design (it matches the other side's better, or under half of its lines; each
            scored rep tried, or the key's own rep), a copied case the key does not name, or a key naming no case
  record    results.jsonl is missing, holds no row, or a line does not read; rows the plan cannot place (rows with
            no protocol beside an unscored plan entry); a council protocol gate.json declares with no scored row
            of a kind its plan entries carry (the council never started); a gate.json that does not read as a
            list of protocols, or names one no plan entry or row runs: what cannot be read is not passed

Exit 0 when the run passes, 3 when it is void (never 1: a crash exits 1, and a caller reads every other non-zero as
"could not tell", which stops it too), 2 on a usage error. A void verdict writes RUN_DIR/VOID.md (what broke, what
each blocker needs, the spend so far) unless --no-report; a pass removes a VOID.md this gate wrote earlier. A VOID.md
the gate did not write, or one the owner has since written in (its last line is the digest of the rest), is never
written over or removed: the report goes to VOID.gate.txt beside it. A rows file other than
results.jsonl (--results) has its own report, VOID.<stem>.md.
Stdlib only, Python 3.9.
"""
import argparse
import importlib.machinery
import importlib.util
import json
import os
import re
import sys
import time

VOID_RC = 3
REPORT = "VOID.md"
REPORT_HEAD = "# Void: this bench run hands the owner no scoring"
# a blinded copy naming an earlier version of itself: the word a synthesis's draft was swapped for in the 2026-11-09
# copy ("Changed from the first version:", "the first version's rule"). Judged only on a line the blinding changed (one
# its keyed design does not hold as written): every such tell was a hand rewrite, while "S1 ships a first version" or
# "the previous version of dispatch" in the design itself is its subject (round 2's review). `draft` is left to the
# bench's own DRAFT, which knows its subject
SELF_REF = re.compile(r"\b(first|earlier|previous|prior) version\b"
                      r"(?!\s+of\b(?!\s+(this|the|its) (design|doc|document|proposal|paper)\b))", re.I)
# the line blind.py writes at the head of each copy and in place of its Written-by line: a copy's own furniture
TITLE = re.compile(r"^# Design \S+ — .* \(blinded\)$")
SHORT = 20   # a line shorter than this (a heading, a table rule) says nothing about which design it came from


class Unreadable(Exception):
    pass


def read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise Unreadable("%s does not read: %s" % (os.path.basename(path), e))


def read_rows(path):
    if not os.path.exists(path):
        raise Unreadable("no %s: the run's record" % os.path.basename(path))
    rows = []
    with open(path) as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                raise Unreadable("%s line %d does not read" % (os.path.basename(path), n))
            if not isinstance(row, dict):
                raise Unreadable("%s line %d is no row" % (os.path.basename(path), n))
            rows.append(row)
    if not rows:
        raise Unreadable("%s holds no row" % os.path.basename(path))
    return rows


def readable_rows(path):
    """(rows, lines that did not read): every row a torn file still holds, for the spend a void report states."""
    rows, bad = [], 0
    try:
        with open(path) as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    bad += 1
                    continue
                if isinstance(row, dict):
                    rows.append(row)
                else:
                    bad += 1
    except (OSError, ValueError):
        pass
    return rows, bad


def case_of(row):
    return row.get("case") or row.get("task")


def stem(path):
    b = os.path.basename(str(path))
    return b[:-5] if b.endswith(".json") else b


def plan_entries(plan):
    """[(case, kind or None, protocol, rep)] from a protocol plan's 4-lists or a builder plan's [task, arm, rep]."""
    out = []
    for e in plan if isinstance(plan, list) else []:
        if isinstance(e, list) and len(e) in (3, 4) and isinstance(e[-1], int) and not isinstance(e[-1], bool):
            out.append((stem(e[0]), e[1], e[2], e[3]) if len(e) == 4 else (stem(e[0]), None, e[1], e[2]))
        else:
            raise Unreadable("plan.json holds an entry that is neither [case, kind, protocol, rep] nor [task, arm, rep] "
                             "with a whole-number rep")
    return out


def scored(rows, plan):
    """[(row, protocol, kind)] for the scored rows: those plan.json names (every row without one). A row with no
    `protocol` (a builder bench's own row, run as a protocol's control) and no plan entry of its own arm takes the
    one plan entry of its case, kind and rep that no other row took, in a protocol plan only and only where every such
    row of that case and rep ran one arm: on a builder plan, or beside a stray arm, a row off the plan is not scored
    (it would stand in for an arm it never ran). A later row of the same run replaces an earlier one, on both roads
    (a failed run's re-run is the one scored)."""
    def kind_of(r, k=None):
        return k or r.get("kind") or ("build" if r.get("task") else None)   # the plan's word first: it is the bench's

    if plan is None:
        last = {}
        for r in rows:
            last[(case_of(r), r.get("protocol") or r.get("arm"), r.get("rep"))] = r
        return [(r, p, kind_of(r)) for (_c, p, _rep), r in last.items()]
    entries = plan_entries(plan)
    by_key = {(c, p, rep): k for c, k, p, rep in entries}
    got, placed = {}, set()
    for r in rows:
        p = r.get("protocol") or r.get("arm")
        key = (case_of(r), p, r.get("rep"))
        if key in by_key:
            if key in got:
                placed.discard(id(got[key][0]))
            got[key] = (r, p, kind_of(r, by_key[key]))
            placed.add(id(r))
    if all(k is None for _c, k, _p, _rep in entries):
        return list(got.values())
    arms = {}
    for r in rows:
        if not r.get("protocol") and id(r) not in placed and (case_of(r), r.get("arm"), r.get("rep")) not in by_key:
            arms.setdefault((case_of(r), r.get("rep")), set()).add(r.get("arm"))
    # a protocol that labels its rows of a kind never ran unlabelled in that kind (a design control's label says nothing
    # of the build control's builder rows)
    labelled = {(r.get("protocol"), kind_of(r)) for r in rows if r.get("protocol")}
    for r in reversed(rows):   # the newest first, so a re-run takes the entry before the run it replaced
        if r.get("protocol") or id(r) in placed or (case_of(r), r.get("arm"), r.get("rep")) in by_key:
            continue
        if len(arms.get((case_of(r), r.get("rep")), ())) != 1:
            continue
        k = kind_of(r)
        free = [(c, p, rep) for c, kk, p, rep in entries if c == case_of(r) and rep == r.get("rep")
                and kk in (None, k) and (c, p, rep) not in got and (p, kk or k) not in labelled]
        if len(free) == 1:
            got[free[0]] = (r, free[0][1], kind_of(r, by_key[free[0]]))
    return list(got.values())


def unplaced(rows, plan, picked):
    """A `record` reason per case and rep of a protocol plan where rows with no protocol stand while a plan entry is
    unscored, and scored() could not say which entry they ran (rows of two arms, or one arm facing two free entries):
    left out silently, a wholly void control would pass (round 3's review; one arm, the finish review)."""
    if plan is None:
        return []
    entries = plan_entries(plan)
    if all(k is None for _c, k, _p, _rep in entries):
        return []   # a builder plan: an off-plan arm is no stand-in, and a planned arm with no row is no reason
    by_key = {(c, p, rep) for c, _k, p, rep in entries}
    ids = {id(r) for r, _p, _k in picked}
    taken = {(case_of(r), p, r.get("rep")) for r, p, _k in picked}
    groups = {}
    for r in rows:
        if r.get("protocol") or id(r) in ids or (case_of(r), r.get("arm"), r.get("rep")) in by_key:
            continue
        groups.setdefault((case_of(r), r.get("rep")), set()).add(str(r.get("arm")))
    out = []
    for (case, rep), arms in sorted(groups.items(), key=str):
        free = sorted(p for c, _k, p, rp in entries if c == case and rp == rep and (c, p, rp) not in taken)
        if free:
            out.append({"check": "record", "what": "%s r%s: rows of %s stand where the plan's %s has no scored row, and "
                        "which entry they ran cannot be told" % (case, rep, ", ".join(sorted(arms)), "/".join(free)),
                        "needs": "the stray rows out of the rows file, or the run's protocol written on each row"})
    return out


def raw_dir(run, case, protocol, rep):
    return os.path.join(run, "designs", "raw", "%s-%s-r%s" % (case, protocol, rep))


def first_file(*paths):
    for p in paths:
        if os.path.isfile(p):
            return p
    return None


def council_ran(row):
    rec = row.get("council_review") if "council_review" in row else row.get("council")
    return isinstance(rec, dict) and bool(rec.get("ran"))


def council_output(run, row, protocol):
    """(produced, why) for one row of a council protocol, from the run's own files."""
    if "council_review" in row:   # a build: each round's arms, as council wrote them
        rec = row.get("council_review")
        if not isinstance(rec, dict) or not rec.get("ran"):
            return False, "the council's review never ran"
        rounds = rec.get("rounds") or [rec]
        states = []
        for rnd in rounds:
            for arm, x in sorted(((rnd or {}).get("arms") or {}).items()):
                st = (x or {}).get("state") if isinstance(x, dict) else None
                if st == "ok":
                    return True, ""
                states.append("%s %s" % (arm, st or "no state"))
        return False, "no arm of the review answered (%s)" % ("; ".join(states) or "no arm recorded")
    state = first_file(*(os.path.join(raw_dir(run, case_of(row), protocol, row.get("rep")), "folder", "council", n)
                         for n in ("state.json", "state.json.txt")))
    if not state:
        if not council_ran(row):
            return False, "the council never ran"
        return False, "no council record in the run's files (designs/raw/…/folder/council/state.json)"
    try:
        st = read_json(state)
    except Unreadable as e:
        return False, str(e)
    papers = ((st.get("labels") or {}).get("papers") or {}) if isinstance(st, dict) else {}
    if papers:
        return True, ""
    arms = ((st.get("receipt") or {}).get("states") or {}) if isinstance(st, dict) else {}
    told = "; ".join("%s %s" % (a, s) for a, s in sorted(arms.items()))
    return False, "no arm's paper reached the synthesis%s" % (" (%s)" % told if told else "")


def council_protos(picked, declared):
    # a declaration adds a protocol whose council never started; it never takes away one the rows show ran: gate.json
    # is a session's word, and the rows are the run's
    return set(declared or ()) | {p for r, p, _k in picked if council_ran(r) or "council_review" in r}


def check_council(run, picked, declared, plan=None):
    reasons = []
    protos = council_protos(picked, declared)
    seen = set()
    for c, k, p, _rep in sorted(plan_entries(plan) if plan is not None else (), key=str):
        # a builder plan's entry has no kind (its rows score as "build"): any scored row of the protocol answers it
        if p in set(declared or ()) and (p, k) not in seen and not any(
                pp == p and (k is None or kk == k) for _r, pp, kk in picked):
            seen.add((p, k))
            reasons.append({
                "check": "council",
                "what": "%s%s: declared a council protocol in gate.json, and it wrote no scored row — the council never "
                        "started" % (p, " (%s)" % k if k else ""),
                "needs": "the protocol's runs, each writing its row; a new run, never these rows re-scored"})
    groups = {}
    for r, p, k in picked:
        if p in protos:
            groups.setdefault((p, k), []).append(r)
    for (p, k), rows in sorted(groups.items(), key=lambda x: (str(x[0][0]), str(x[0][1]))):
        out = [(r, council_output(run, r, p)) for r in rows]
        if any(ok for _r, (ok, _w) in out):
            continue
        reasons.append({
            "check": "council",
            "what": "%s%s: the council, what sets this protocol apart, produced nothing in any of its %d case%s — %s" % (
                p, " (%s)" % k if k else "", len(rows), "" if len(rows) == 1 else "s",
                "; ".join("%s: %s" % (case_of(r), w) for r, (_ok, w) in out)),
            "needs": "an arm that answers: each refusal's own reason fixed, then one council run alone showing a "
                     "paper in the synthesis; a new run after that, never these rows re-scored",
        })
    return reasons


def load_blind(run):
    """The run's own blind.py, loaded without running its main or writing bytecode into the record; None if absent."""
    path = os.path.join(run, "blind.py")
    if not os.path.isfile(path):
        return None
    name = "voidgate_blind_%d" % abs(hash(os.path.abspath(path)))
    was = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loader = importlib.machinery.SourceFileLoader(name, path)
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
        sys.modules[name] = mod   # as an import does: dataclasses and pickle look a class's module up there
        sys.path.insert(0, os.path.dirname(path))   # as `python3 blind.py` would: its own folder's modules import
        try:
            loader.exec_module(mod)
        finally:
            sys.path.remove(os.path.dirname(path))
    except (Exception, SystemExit) as e:   # a script that will not load cannot refuse: what cannot be read voids;
        # a SystemExit at its top level (an unguarded main) would otherwise end the gate with the script's own code
        raise Unreadable("blind.py does not load: %s%s" % (type(e).__name__, ": %s" % e if str(e) else ""))
    finally:
        sys.dont_write_bytecode = was
        sys.modules.pop(name, None)
    norm = getattr(mod, "normalise", None)
    if callable(norm):
        def safe(text, _norm=norm, _dir=os.path.dirname(path)):  # noqa: B008 binds the script's folder once, at definition
            # blind.py refuses with SystemExit (its rewrite()); at the gate that is a failure to judge, never an exit.
            # Its own folder is on the path while it runs, as at load: a lazy import of a sibling module still finds it
            sys.path.insert(0, _dir)
            try:
                return _norm(text)
            except SystemExit as e:
                raise RuntimeError("normalise exited: %s" % e)
            finally:
                sys.path.remove(_dir)
        mod.normalise = safe
    return mod


def tells(mod):
    """[(what, pattern, changed_only)]: blind.py's own refusal on every line, the gate's SELF_REF on changed lines."""
    pats = [("names an earlier version of itself", SELF_REF, True)]
    for attr, what in (("PROCESS", "names the process (blind.py's PROCESS)"), ("DRAFT", "names a draft (blind.py's DRAFT)")):
        pat = getattr(mod, attr, None) if mod else None
        if hasattr(pat, "search"):
            pats.append((what, pat, False))
    return pats


def copies(run):
    """{case: {label: path}} for the blinded copies, and the other files under designs/blind/."""
    root = os.path.join(run, "designs", "blind")
    found, stray = {}, []
    if not os.path.isdir(root):
        return found, stray
    for dirpath, dirs, files in os.walk(root):
        dirs.sort()
        rel = os.path.relpath(dirpath, root)
        for f in sorted(files):
            if f.startswith("."):
                continue   # a Finder .DS_Store or an editor's swap file: no reader's text
            if rel != "." and os.sep not in rel and f.endswith(".md"):
                found.setdefault(rel, {})[f[:-3]] = os.path.join(dirpath, f)
            else:
                stray.append(os.path.relpath(os.path.join(dirpath, f), run))
    return found, stray


def body(text, mark):
    """(number, line) for each line of a copy that is the design's own: not its title nor the blinding's marker."""
    for n, line in enumerate(text.split("\n"), 1):
        if TITLE.match(line) or (mark and line.strip() == mark):
            continue
        yield n, line


def check_blinding(run, found, stray, key, mod, designs=None, load_error=None):
    """DESIGNS: {(case, label): the lines of the design(s) the key says the copy came from}, or no entry when unknown
    (every line is then judged as changed)."""
    reasons, designs = [], designs or {}
    mark = getattr(mod, "MARK", None) if mod else None
    for f in stray:
        reasons.append({"check": "blinding", "what": "%s sits beside the blinded copies, where the owner reads" % f,
                        "needs": "move it out of designs/blind/ (a strip log or key lives in key/)"})
    if found and not key:
        reasons.append({"check": "blinding", "what": "blinded copies with no key/blind-key.json: no one can tell which "
                        "protocol wrote which", "needs": "the blinding script's key, written with the copies"})
    if key and not found:
        reasons.append({"check": "blinding", "what": "key/blind-key.json with no blinded copy under designs/blind/",
                        "needs": "the copies the key names"})
    if found and not all(hasattr(getattr(mod, a, None), "search") for a in ("PROCESS", "DRAFT")):
        reasons.append({"check": "blinding", "what": "blinded copies with no blind.py that loads and holds PROCESS and "
                        "DRAFT: the bench's own refusal cannot be run again%s" % (" (%s)" % load_error if load_error
                                                                                 else ""),
                        "needs": "the blinding script the copies were made with, kept as blind.py beside the run"})
    pats = tells(mod)
    for case in sorted(found):
        if mark:
            counts = {}
            for label, path in found[case].items():
                try:
                    counts[label] = sum(1 for l in open(path).read().split("\n") if l.strip() == mark)
                except (OSError, ValueError):
                    pass
            if len(set(counts.values())) > 1:
                reasons.append({"check": "blinding", "what": "%s: its copies hold unlike counts of the blinding's marker "
                                "line (%s), which tells them apart" % (case, ", ".join(
                                    "%s %d" % kv for kv in sorted(counts.items()))),
                                "needs": "the copies made again with one marker line each (blind.py's own rule)"})
        for label in sorted(found[case]):
            path = found[case][label]
            try:
                text = open(path).read()
            except (OSError, ValueError) as e:
                reasons.append({"check": "blinding", "what": "%s does not read: %s" % (os.path.relpath(path, run), e),
                                "needs": "the copy, readable"})
                continue
            hits = []
            own = designs.get((case, label))
            for n, line in body(text, mark):
                changed = own is None or line.strip() not in own
                for what, pat, changed_only in pats:
                    if (changed or not changed_only) and pat.search(line):
                        hits.append((n, what, line.strip()))
                        break
            if mod is not None and callable(getattr(mod, "normalise", None)):
                try:
                    norm = mod.normalise(text)
                except Exception as e:
                    norm = None
                    hits.append((0, "makes blind.py's normalise fail (%s)" % type(e).__name__, ""))
                if norm is not None and norm != text:
                    # what normalise rewrites (the synthesis's ◆ marks, a run folder naming its protocol) names the
                    # making too: a copy blind.py made is a fixed point of it
                    a, b = text.split("\n"), norm.split("\n")
                    diff = [(n, l) for n, (l, m) in enumerate(zip(a, b), 1) if l != m] or [(0, "")]
                    hits += [(n, "holds what blind.py's normalise rewrites", l.strip()) for n, l in diff]
            if hits:
                shown = "; ".join("line %d %s: %s" % (n, w, (l[:80] + "…") if len(l) > 80 else l) for n, w, l in hits[:5])
                reasons.append({
                    "check": "blinding",
                    "what": "%s still names how it was made in %d line%s — %s%s" % (
                        os.path.relpath(path, run), len(hits), "" if len(hits) == 1 else "s", shown,
                        "; and %d more" % (len(hits) - 5) if len(hits) > 5 else ""),
                    "needs": "each line rewritten as a design with no such past would say it (blind.py's REWRITES) "
                             "and the copies made again; never handed as they are",
                })
    return reasons


def check_half_void(picked):
    reasons = []
    by = {}
    for r, p, k in picked:   # by kind too, as the council's check: one kind's void rows never hide behind another's
        by.setdefault((p, k), []).append(r)
    for p, k in sorted(by, key=str):
        rows = by[(p, k)]
        void = [r for r in rows if r.get("void")]
        if len(void) * 2 > len(rows):
            reasons.append({
                "check": "half-void",
                "what": "%s%s: %d of %d scored rows are void by the bench's own rule (%s)" % (
                    p, " (%s)" % k if k else "", len(void), len(rows), ", ".join(sorted("%s r%s" % (case_of(r), r.get("rep")) for r in void))),
                "needs": "the leak each row's void_hits names closed, then a new run; a protocol read from under half "
                         "its rows is no reading",
            })
    return reasons


def lines_of(text, mod):
    if mod and hasattr(mod, "normalise"):
        try:
            text = mod.normalise(text)
        except Exception:  # cq: broad-silent a design's own normaliser: one that fails leaves the text as it is
            pass
    return {l.strip() for l in text.split("\n") if len(l.strip()) >= SHORT}


def keyed_designs(run, key, picked, mod):
    """{(case, label): every line of the design(s) the key names for that copy}: each scored rep of its protocol (or
    the key's own rep), normalised as blind.py makes a copy. A side with no such design is left out."""
    out = {}
    cases = key.get("cases") if isinstance(key, dict) else None
    for case, labels in (cases.items() if isinstance(cases, dict) else ()):
        for label, side in (labels.items() if isinstance(labels, dict) else ()):
            side = side if isinstance(side, dict) else {}
            lines = set()
            for r, p, _k in picked:
                if case_of(r) != case or p != side.get("protocol") or side.get("rep") not in (None, r.get("rep")):
                    continue
                raw = first_file(os.path.join(raw_dir(run, case, p, r.get("rep")), "doc.md.txt"),
                                 os.path.join(raw_dir(run, case, p, r.get("rep")), "doc.md"))
                if raw:
                    try:
                        text = open(raw).read()
                    except (OSError, ValueError):
                        continue
                    if mod is not None and callable(getattr(mod, "normalise", None)):
                        try:
                            text = mod.normalise(text)
                        except Exception:  # cq: broad-silent a design's own normaliser: one that fails leaves the text as it is
                            pass
                    lines |= {l.strip() for l in text.split("\n")}
            if lines:
                out[(case, label)] = lines
    return out


def check_pairs(run, found, key, picked, mod, councils=()):
    reasons = []
    if key is None:
        return reasons
    cases = key.get("cases") if isinstance(key, dict) else None
    if not isinstance(cases, dict) or not cases:
        return [{"check": "pairs", "what": "key/blind-key.json names no case: no copy can be told apart",
                 "needs": "the blinding script's key, a side per copy"}]
    side = {}
    for r, p, _k in picked:
        side.setdefault((case_of(r), p), []).append(r)
    mark = getattr(mod, "MARK", None) if mod else None
    for case in sorted(set(found or {}) - set(cases)):
        reasons.append({"check": "pairs", "what": "%s: copied under designs/blind/ but not in the key" % case,
                        "needs": "the key's entry for it, or the copies moved out: an unkeyed pair is never scored"})
    for case in sorted(cases):
        labels = cases[case] if isinstance(cases[case], dict) else {}
        sides = {lab: v if isinstance(v, dict) else {} for lab, v in labels.items()}
        protos = {lab: v.get("protocol") for lab, v in sides.items()}
        bad = []
        if len(labels) < 2:
            bad.append("the key names %d side%s, not a pair" % (len(labels), "" if len(labels) == 1 else "s"))
        if len(set(protos.values())) < len(protos):
            bad.append("two sides keyed to one protocol (%s)" % ", ".join("%s %s" % kv for kv in sorted(protos.items())))
        if set(labels) != set((found or {}).get(case, {})):
            bad.append("the key's sides %s are not the copies %s" % (
                "/".join(sorted(labels)) or "none", "/".join(sorted((found or {}).get(case, {}))) or "none"))
        raws = {}   # protocol -> [(row, lines)], each scored rep (or the key's own) with a design to read
        for lab, p in sorted(protos.items()):
            want = sides[lab].get("rep")
            cands = [r for r in side.get((case, p), []) if want is None or r.get("rep") == want]
            if not cands:
                bad.append("%s is keyed to %s%s, which has no scored row for this case" % (
                    lab, p, "" if want is None else " r%s" % want))
                continue
            for r in cands:
                raw = first_file(os.path.join(raw_dir(run, case, p, r.get("rep")), "doc.md.txt"),
                                 os.path.join(raw_dir(run, case, p, r.get("rep")), "doc.md"))
                if raw:
                    try:
                        raws.setdefault(p, []).append((r, lines_of(open(raw).read(), mod)))
                    except (OSError, ValueError) as e:
                        bad.append("%s's %s design does not read: %s" % (lab, p, type(e).__name__))
            if p not in raws:
                bad.append("%s's %s run has no design under designs/raw/ to check its copy against" % (lab, p))
        for lab, p in sorted(protos.items()):
            path = (found or {}).get(case, {}).get(lab)
            if not path or p not in raws:
                continue
            try:
                mine = {l.strip() for _n, l in body(open(path).read(), mark) if len(l.strip()) >= SHORT}
            except (OSError, ValueError) as e:
                bad.append("%s does not read: %s" % (lab, type(e).__name__))
                continue
            if not mine:
                bad.append("%s is empty" % lab)
                continue
            share = {}
            for q, runs in raws.items():   # each protocol's best rep: the copy was drawn from one of them
                share[q] = max(len(mine & ls) / len(mine) for _r, ls in runs)
            row = max(raws[p], key=lambda x: len(mine & x[1]))[0]
            if share[p] < 0.5 or any(share[q] > share[p] for q in share if q != p):
                bad.append("%s is keyed to %s, yet %d%% of its lines are that design's and %s" % (
                    lab, p, round(100 * share[p]), ", ".join("%d%% %s's" % (round(100 * share[q]), q)
                                                             for q in sorted(share) if q != p) or "no other side"))
                continue
            if row.get("ended") != "success":
                bad.append("%s's %s run (r%s) ended %r, not success" % (lab, p, row.get("rep"), row.get("ended")))
            if row.get("doc_written") is False:
                bad.append("%s's %s run (r%s) wrote no doc" % (lab, p, row.get("rep")))
            if row.get("void"):
                bad.append("%s's %s run (r%s) is void by the bench's own rule" % (lab, p, row.get("rep")))
            if p in councils:
                ok, why = council_output(run, row, p)
                if not ok:
                    bad.append("%s's %s run (r%s) had no council: %s" % (lab, p, row.get("rep"), why))
        if bad:
            reasons.append({"check": "pairs", "what": "%s: %s" % (case, "; ".join(bad)),
                            "needs": "a pair whose two sides ran the protocols the key names, each from its own "
                                     "scored run: a new run of the missing side, or the copies made again from the "
                                     "right designs"})
    return reasons


def started_unrowed(results, rows):
    """Sessions the bench's `<results>.started` names that wrote no row: runs started and cut short, unpriced here."""
    try:
        with open(results + ".started") as f:
            started = [x.strip() for x in f if x.strip()]
    except OSError:
        return 0
    have = {r.get("session") for r in rows}
    return len({s for s in started if s not in have})


def spend(rows, picked=(), unrowed=0, unread=0):
    """The list cost of every row, superseded ones included, and by protocol: a scored row by the protocol it was
    scored as (a builder bench's control row is the plan's `control`, not its arm). A run started with no row is
    counted, not priced: `bench ledger` prices it from its transcripts."""
    total = sum(float(r.get("cost_list") or 0) for r in rows)
    as_ = {id(r): p for r, p, _k in picked}
    # a superseded row of a builder control is filed with the protocol its re-run was scored as, never under its arm
    twin = {(case_of(r), r.get("arm"), r.get("rep")): p for r, p, _k in picked if not r.get("protocol")}
    by = {}
    for r in rows:
        p = (as_.get(id(r)) or r.get("protocol") or twin.get((case_of(r), r.get("arm"), r.get("rep")))
             or r.get("arm") or "?")
        by[p] = by.get(p, 0.0) + float(r.get("cost_list") or 0)
    return {"list": round(total, 4), "rows": len(rows), "unrowed": unrowed, "unread": unread,
            "by_protocol": {k: round(v, 4) for k, v in sorted(by.items())}}


def check(run, results=None):
    """The gate's verdict on RUN: {"void": bool, "reasons": [{"check", "what", "needs"}], "spend": {...}}."""
    run = os.path.abspath(run)
    reasons, rows, picked = [], [], []
    results = results or os.path.join(run, "results.jsonl")
    try:
        rows = read_rows(results)
        plan_p = os.path.join(run, "plan.json")
        plan = read_json(plan_p) if os.path.exists(plan_p) else None
        gate_p = os.path.join(run, "gate.json")
        declared = None
        if os.path.exists(gate_p):
            gate = read_json(gate_p)
            declared = gate.get("council") if isinstance(gate, dict) else None
            if not isinstance(declared, list) or not all(isinstance(x, str) for x in declared):
                # `{}`, a list, a string: no declaration that reads, so the owed rule below still holds
                raise Unreadable("gate.json does not read as {\"council\": [protocol, ...]}")
        picked = scored(rows, plan)
        if not picked:
            raise Unreadable("no row of results.jsonl is a run plan.json names")
        reasons += unplaced(rows, plan, picked)
        known = {p for _r, p, _k in picked} | {e[2] for e in (plan_entries(plan) if plan is not None else ())}
        for p in sorted(set(declared or ()) - known):
            reasons.append({"check": "record", "what": "gate.json names %s, which no plan entry or row runs: a misspelt "
                            "declaration declares nothing" % p, "needs": "gate.json naming the plan's own protocol"})
        if not declared and any("council" in r for r, _p, _k in picked):
            # a control's {"ran": false} and a council that never started read alike: only the bench knows which (a
            # build's `council_review` is carried by its council protocol alone, so it names the protocol itself)
            reasons.append({"check": "record", "what": "rows carry a council record, and no gate.json names the "
                            "protocol the council sets apart: a council that never started would pass unseen",
                            "needs": "gate.json written by the bench with its plan, {\"council\": [the protocol]}"})
        key_p = os.path.join(run, "key", "blind-key.json")
        key = read_json(key_p) if os.path.exists(key_p) else None
        reasons += check_council(run, picked, declared, plan)
        reasons += check_half_void(picked)
        found, stray = copies(run)
        mod, load_error = None, None
        if found or key:
            try:
                mod = load_blind(run)
            except Unreadable as e:   # a blind.py that will not load is the blinding's failure, and the checks go on
                load_error = str(e)
        reasons += check_blinding(run, found, stray, key, mod, keyed_designs(run, key, picked, mod), load_error)
        reasons += check_pairs(run, found, key, picked, mod, council_protos(picked, declared))
    except Unreadable as e:
        reasons.append({"check": "record", "what": str(e), "needs": "a record that reads: what cannot be read is "
                        "never passed"})
    unread = 0
    if not rows:   # a torn rows file: the spend is still every row that reads, and the report says how many did not
        rows, unread = readable_rows(results)
    return {"void": bool(reasons), "reasons": reasons,
            "spend": spend(rows, picked, started_unrowed(results, rows), unread)}


def money(amount):
    """The core's "$<list> ($<eff> effective)"; without the core, the list price said plainly as such (a core that is
    not found ends its finder with SystemExit, which is caught too)."""
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        import _regatta
        return _regatta.common().cost_text(amount)
    except (Exception, SystemExit):
        return "$%.2f (effective unknown: the core is not in this copy)" % amount


def report_text(run, verdict):
    s = verdict["spend"]
    out = [REPORT_HEAD, "",
           "Written by the void gate (plumb's `bench void-check`) for `%s`. The run did not measure what it set out "
           "to measure, so no blinded comparison, score or scoring item goes to the owner from it, and nothing more "
           "is spent on it. What each blocker needs is for a new run; these rows stay the record of what ran." %
           os.path.basename(os.path.abspath(run)), "", "## What broke", ""]
    for n, r in enumerate(verdict["reasons"], 1):
        out.append("%d. **%s** — %s" % (n, r["check"], r["what"]))
        out.append("   Needs: %s." % r["needs"].rstrip("."))
    out += ["", "## The spend so far", "",
            ("%s on the Anthropic list over the %d run%s with a row (superseded ones included)%s%s" % (
                money(s["list"]), s["rows"], "" if s["rows"] == 1 else "s",
                "; by protocol: " + ", ".join("%s %s" % (p, money(v)) for p, v in s["by_protocol"].items())
                if len(s["by_protocol"]) > 1 else "",
                "; %d more run%s started and wrote no row, not counted here (`bench ledger` prices them from their "
                "transcripts)" % (s["unrowed"], "" if s["unrowed"] == 1 else "s") if s.get("unrowed") else "")
            + ("; %d line%s of the rows file did not read and %s not counted" % (
                s["unread"], "" if s["unread"] == 1 else "s", "is" if s["unread"] == 1 else "are")
               if s.get("unread") else "") + "."), ""]
    text = "\n".join(out)
    return text + DIGEST % digest(text) + "\n"


DIGEST = "<!-- void gate: sha256 %s -->"


def digest(text):
    """The report's own digest, over its text with trailing newlines dropped (as ours() reads it back)."""
    import hashlib
    return hashlib.sha256(text.rstrip("\n").encode("utf-8")).hexdigest()


def ours(path):
    """True for a report the gate wrote and nobody has written in since: its head, and a last line that is the digest
    of everything before it. An owner's note in it (the owner answers documents inline) makes it the owner's."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, ValueError):
        return False
    body, _nl, last = text.rstrip("\n").rpartition("\n")
    return text.startswith(REPORT_HEAD + "\n") and last == DIGEST % digest(body)


def report_name(results=None):
    """VOID.md for a run's results.jsonl; VOID.<stem>.md for another rows file in the folder, so one file's pass never
    removes another's report. The name a report takes beside a file the gate did not write ends `.gate.txt`, which no
    report name does, so the two never meet."""
    base = os.path.basename(results) if results else "results.jsonl"
    return REPORT if base == "results.jsonl" else "VOID.%s.md" % (base[:-6] if base.endswith(".jsonl") else base)


def settle(run, verdict, write=True, results=None):
    """Write the run's VOID.md on a void verdict (VOID.gate.txt beside it where a file of that name the gate did not
    write stands); remove the gate's own when the run passes. The report's path or None."""
    name = report_name(results)
    path = os.path.join(run, name)
    besides = [os.path.join(run, name[:-3] + ".gate.txt")]
    n = 2
    while os.path.exists(besides[-1]):   # every report beside one the owner holds, as far as they go
        besides.append(os.path.join(run, "%s.gate.%d.txt" % (name[:-3], n)))
        n += 1
    if verdict["void"]:
        if not write:
            return None
        text = report_text(run, verdict)   # composed first: a failure here leaves no empty report behind
        # the first report file the gate may write: its own, or the next free name past every one the owner wrote in
        for cand in [path] + besides:
            if not os.path.exists(cand) or ours(cand):
                path = cand
                break
        tmp = "%s.%d.tmp" % (path, os.getpid())
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
        return path
    for p in [path] + besides:
        if write and ours(p):
            os.remove(p)
    return None


def say(verdict, run, report=None, as_json=False, stream=None):
    stream = stream or sys.stdout
    if as_json:
        stream.write(json.dumps(dict(verdict, report=report), indent=1) + "\n")
        return
    if not verdict["void"]:
        stream.write("PASS %s: the run measured what it set out to; scoring may go to the owner\n" % run)
        return
    stream.write("VOID %s: %d reason%s; no scoring goes to the owner%s\n" % (
        run, len(verdict["reasons"]), "" if len(verdict["reasons"]) == 1 else "s",
        " (the report: %s)" % report if report else ""))
    for r in verdict["reasons"]:
        stream.write("  %s: %s\n" % (r["check"], r["what"]))


def gate(run, results=None, write=True, as_json=False, stream=None):
    """The whole road a scoring writer calls first: judge, settle VOID.md, say it. Returns 0 or VOID_RC."""
    verdict = check(run, results)
    report = settle(run, verdict, write, results)
    say(verdict, run, report, as_json, stream)
    return VOID_RC if verdict["void"] else 0


def scoring_doc(run, doc, title=None, stream=None, results=None):
    """The owner's scoring doc for RUN's blinded pairs, written to DOC only once the gate passes: one D-item per
    case, its copies linked, no pick recommended. A void run gets its VOID.md instead and no item. Returns 0, VOID_RC,
    or 2 (nothing to score, or DOC already there: an answered doc is never written over)."""
    stream = stream or sys.stdout
    run = os.path.abspath(run)
    if os.path.exists(doc):
        stream.write("score-doc: %s is there already: an answered doc is never written over\n" % doc)
        return 2
    rc = gate(run, results, stream=stream)
    if rc:
        return rc
    found, _stray = copies(run)
    if not found:
        stream.write("score-doc: no blinded pairs under %s/designs/blind/: nothing to score\n" % run)
        return 2
    here = os.path.dirname(os.path.abspath(doc))
    key_rel = os.path.relpath(os.path.join(run, "key", "blind-key.json"), here)
    day = time.strftime("%Y-%m-%d")
    name = title or os.path.basename(run)
    out = ["# %s — score %d blinded pair%s (%s)" % (name, len(found), "" if len(found) == 1 else "s", day), "",
           "Written by plumb's `bench score-doc` on %s, after the void gate passed on the run's record." % day, "",
           "Status: proposed", "",
           "**Legend.** D<n> a score only the owner gives; A, B … the designs of one case, in the order the blinding "
           "drew.", "",
           "## What you are scoring", "",
           "Each case's designs answer one brief, once per protocol. Which is which is in `%s`; open it only after "
           "you answer. Length is no signal." % key_rel, ""]
    for n, case in enumerate(sorted(found), 1):
        labels = sorted(found[case])
        links = " · ".join("[Design %s](%s)" % (lab, os.path.relpath(found[case][lab], here)) for lab in labels)
        opts = [(lab, "%s is better" % lab, "one reading for %s's protocol" % lab) for lab in labels]
        tie = chr(ord(labels[-1][0]) + 1) if len(labels[-1]) == 1 and labels[-1].isupper() else "None"
        opts.append((tie, "no difference worth paying for", "a tie: the cheaper protocol stands for this case"))
        out += ["- **D%d — %s: which design is better?** %s" % (n, case, links)]
        out += ["  - %s — %s" % (o, w) for o, w, _g in opts]
        out += ["", "  | | Gets | Costs or risks | Outcome when |", "  | --- | --- | --- | --- |"]
        out += ["  | %s | %s | none | once you answer |" % (o, g) for o, _w, g in opts]
        out += ["", "  Reversible: no", "",
                "  ➤ Recommended: none until the owner scores it — a blinded score is yours alone; any pick here "
                "would unblind it", "", "  ➤ Answer:", "", ""]
    with open(doc, "w", encoding="utf-8") as f:
        f.write("\n".join(out).rstrip("\n") + "\n")
    stream.write("score-doc: %s, %d item%s\n" % (doc, len(found), "" if len(found) == 1 else "s"))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="void-check", description=__doc__.split("\n\n")[0])
    ap.add_argument("run", help="the run's folder")
    ap.add_argument("--results", help="the rows file, if not RUN/results.jsonl")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-report", action="store_true", help="judge only: write or remove no VOID.md")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.run):
        ap.error("no folder %s" % a.run)
    rows = a.results or os.path.join(a.run, "results.jsonl")
    if not os.path.isfile(rows):   # a usage error, never a void report written for a typo or a folder of no run
        ap.error("no results file %s" % rows)
    return gate(a.run, a.results, not a.no_report, a.json)


if __name__ == "__main__":
    sys.exit(main())
