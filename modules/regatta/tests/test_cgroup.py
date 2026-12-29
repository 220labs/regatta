"""R16: CPU pinning and quota each constrain suite workers, independently of the test host."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hooks"))
import cgroup  # noqa: E402


class AffinityTests(unittest.TestCase):
    def test_affinity_and_quota(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for quota, mask, want in (("max 100000", {2, 7}, 2),
                                      ("300000 100000", {2}, 1),
                                      ("150000 100000", {2, 7, 9}, 2),
                                      ("bad", {9}, 1)):
                (root / "cpu.max").write_text(quota)
                with patch.object(cgroup.os, "sched_getaffinity", return_value=mask, create=True):
                    self.assertEqual(cgroup.pool_jobs(8, root), want)
                    self.assertEqual(cgroup.pool_jobs(1, root), 1)

    def test_absent_or_unreadable_affinity(self):
        for error in (AttributeError(), OSError()):
            with patch.object(cgroup.os, "sched_getaffinity", side_effect=error, create=True):
                self.assertIsNone(cgroup.affinity_cpus())
                with patch.object(cgroup, "cgroup_quota", return_value=(150000, 100000)):
                    self.assertEqual(cgroup.pool_jobs(8), 2)


if __name__ == "__main__":
    unittest.main()
