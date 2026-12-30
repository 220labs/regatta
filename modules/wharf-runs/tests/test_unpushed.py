#!/usr/bin/env python3
"""A laptop's own report on the hosts ref (tidy-pass D1-A): `dispatch-queue unpushed put|get` and the sweep's start of it.

    python3 test_unpushed.py <dispatch-queue> <temp folder>        (test_tidy.sh runs it, its config dir under the folder)

A scratch bare repository stands for the queue home; no network, no launchd."""
import argparse
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

DQ, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta" / "tests"))   # the core's suite guard
import own_config  # noqa: E402

own_config.own(T, "test_tidy.sh")
CFG = Path(os.environ["REGATTA_CONFIG"])
HOME_REPO = T / "unpushed-q.git"
subprocess.run(["git", "init", "-q", "--bare", str(HOME_REPO)], check=True)
(CFG / "wharf-runs" / "queue-repo").write_text("%s\n" % HOME_REPO)


def report(host="laptop", **kw):
    row = {"branch": "claude/laptop/2026-11-05-x", "ahead": 2, "wt": True, "kind": "dispatched"}
    d = {"v": 1, "host": host, "at": int(time.time()), "repos": {"example/repo": {"rows": [row], "clean": []}},
         "kept_back": {"confidential": 1, "guarded": 0}, "restack_at": None, "logs_unread": False}
    d.update(kw)
    return d


def run(*args, host="laptop", stdin=None):
    env = dict(os.environ, DISPATCH_HOST=host)
    return subprocess.run([sys.executable, str(DQ), "unpushed", *args], input=stdin, capture_output=True, text=True, env=env, timeout=120)


def load():
    ld = importlib.machinery.SourceFileLoader("dq_unpushed", str(DQ))
    q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(q)
    return q


class Put(unittest.TestCase):
    def test_a_report_goes_out_and_comes_back_beside_what_the_ref_holds(self):
        tree = subprocess.run(["git", "-C", str(HOME_REPO), "hash-object", "-w", "--stdin"], input="{}", capture_output=True, text=True).stdout.strip()
        sub = subprocess.run(["git", "-C", str(HOME_REPO), "mktree"], input="100644 blob %s\tnode-a.json\n" % tree, capture_output=True, text=True).stdout.strip()
        root = subprocess.run(["git", "-C", str(HOME_REPO), "mktree"], input="040000 tree %s\thosts\n040000 tree %s\trotation\n" % (sub, sub),
                              capture_output=True, text=True).stdout.strip()
        sha = subprocess.run(["git", "-C", str(HOME_REPO), "commit-tree", root, "-m", "x"], capture_output=True, text=True).stdout.strip()
        subprocess.run(["git", "-C", str(HOME_REPO), "update-ref", "refs/regatta/hosts", sha], check=True)
        r = run("put", stdin=json.dumps(report()))
        self.assertEqual((r.returncode, json.loads(r.stdout)["result"]), (0, "pushed"), r.stderr)
        got = json.loads(run("get", host="buildbox").stdout)
        self.assertEqual(got["hosts"]["laptop"]["kept_back"], {"confidential": 1, "guarded": 0}, got)
        names = subprocess.run(["git", "-C", str(HOME_REPO), "ls-tree", "-r", "--name-only", "refs/regatta/hosts"], capture_output=True, text=True).stdout.split()
        self.assertEqual(names, ["hosts/node-a.json", "rotation/node-a.json", "unpushed/laptop.json"])

    def test_what_is_no_report_of_this_laptop_is_refused(self):
        before = subprocess.run(["git", "-C", str(HOME_REPO), "for-each-ref"], capture_output=True, text=True).stdout
        for body in ("{", "[]", json.dumps(report(host="node-a")), json.dumps(report(at=int(time.time()) + 9000)),
                     json.dumps(report(repos={"r": {"rows": [{"branch": 1}], "clean": []}}))):
            self.assertEqual(run("put", stdin=body).returncode, 2, body)
        self.assertEqual(run("put", host="node-a", stdin=json.dumps(report(host="node-a"))).returncode, 2, "a host that is no laptop")
        self.assertEqual(run("put", "--host", "laptop", stdin=json.dumps(report())).returncode, 2, "another's word for the host")
        self.assertEqual(subprocess.run(["git", "-C", str(HOME_REPO), "for-each-ref"], capture_output=True, text=True).stdout, before)


class Done(unittest.TestCase):
    def test_only_a_report_that_is_out_marks_the_read_done(self):
        q = load()
        rep = T / "unpushed-done.json"
        rep.write_text(json.dumps(report()))
        for st, marked in (("contended", False), ("down", False), ("pushed", True), ("unchanged", True)):
            d = T / "unpushed-done" / st
            args = argparse.Namespace(un_verb="put", host=None, file=str(rep), cached=False)
            with patch.object(q, "qdir", lambda d=d: d), patch.object(q, "home", lambda: "/q"), patch.object(q, "host_name", lambda: "laptop"), \
                    patch.object(q, "retirement_view", dict), patch.object(q, "event", lambda *a, **k: None), \
                    patch.object(q, "Hosts", lambda url, st=st: SimpleNamespace(put_rotation=lambda *a, **k: (st, ""))), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(q.cmd_unpushed(args, None), 0 if marked else 6, st)
            self.assertEqual((d / "unpushed-put.done").exists(), marked, st)


class Tend(unittest.TestCase):
    def tend(self, host="laptop", lines=(), age=None, home="/q", done=None):
        q, calls = load(), []
        d = T / "unpushed-qdir" / str(time.time_ns())
        d.mkdir(parents=True)
        for name, old in (("unpushed-put.stamp", age), ("unpushed-put.done", done)):
            if old is not None:
                (d / name).touch()
                os.utime(d / name, (time.time() - old,) * 2)
        with patch.object(q, "qdir", lambda: d), patch.object(q, "home", lambda: home), patch.object(q, "host_name", lambda: host), \
                patch.object(q.common, "config_lines", lambda key: list(lines)), \
                patch.object(q.subprocess, "Popen", lambda a, **k: calls.append((a, k))):
            q.unpushed_tend()
            q.unpushed_tend()
        return calls

    def test_a_laptops_sweep_starts_one_read_and_sleep_only_delays_it(self):
        calls = self.tend()
        self.assertEqual(len(calls), 1, calls)
        self.assertEqual(calls[0][0][-2:], ["--self-report", "--put"])
        self.assertTrue(calls[0][1]["start_new_session"] and Path(calls[0][0][1]).is_file())
        self.assertEqual(len(self.tend(age=7200, done=7000)), 0, "a report put this half day")
        self.assertEqual(len(self.tend(age=600)), 0, "a read may still be going")
        self.assertEqual(len(self.tend(age=7200)), 1, "a read that put nothing is tried again after an hour")
        self.assertEqual(len(self.tend(age=7200, done=13 * 3600)), 1, "and so is one after an older put")
        self.assertEqual(len(self.tend(age=5 * 86400)), 1, "a lid shut for five days: the first sweep after it")
        self.assertEqual(len(self.tend(age=-9000)), 1, "a stamp in the future is no recent read")

    def test_no_other_host_and_no_suite_starts_one(self):
        self.assertEqual(self.tend(host="node-a"), [])
        self.assertEqual(self.tend(lines=["off"]), [])
        self.assertEqual(self.tend(home=""), [])


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
