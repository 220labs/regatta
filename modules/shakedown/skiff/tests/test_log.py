import tempfile
import unittest
from pathlib import Path

from skiff.log import append, read


class LogTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "log"

    def test_absent(self):
        self.assertEqual(read(self.path), [])

    def test_order(self):
        append(self.path, "cast off")
        append(self.path, "landed")
        self.assertEqual(read(self.path), ["cast off", "landed"])

    def test_utf8(self):
        append(self.path, "café")
        self.assertEqual(read(self.path), ["café"])

    def test_bad_entries(self):
        for entry in ("", "two\nlines", "two\rlines"):
            with self.assertRaises(ValueError):
                append(self.path, entry)
