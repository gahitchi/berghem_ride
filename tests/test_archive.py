# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import tempfile
import unittest
from pathlib import Path
import zipfile
from geo.archive import inventory, extract

class ArchiveTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.archive = self.root / "source.zip"
        with zipfile.ZipFile(self.archive, "w") as z:
            z.writestr("data/elevation.tif", b"fixture")
            z.writestr("../escape", b"unsafe")
    def test_inventory(self):
        r = inventory(self.archive)
        self.assertEqual(len(r["members"]), 2)
        self.assertFalse(r["geometry_validated"])
    def test_extract(self):
        out = self.root / "output.tif"
        r = extract(self.archive, "data/elevation.tif", out)
        self.assertEqual(r["sha256"], hashlib.sha256(b"fixture").hexdigest())
        self.assertEqual(out.read_bytes(), b"fixture")
    def test_budget(self):
        out = self.root / "output"
        with self.assertRaises(ValueError):
            extract(self.archive, "data/elevation.tif", out, 3)
        self.assertFalse(out.exists())
    def test_traversal(self):
        with self.assertRaises(ValueError):
            extract(self.archive, "../escape", self.root / "output")
    def test_no_overwrite(self):
        out = self.root / "output"
        out.write_bytes(b"keep")
        with self.assertRaises(ValueError):
            extract(self.archive, "data/elevation.tif", out)
        self.assertEqual(out.read_bytes(), b"keep")
    def test_missing(self):
        with self.assertRaises(ValueError):
            extract(self.archive, "missing", self.root / "output")
    def test_duplicate(self):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(self.archive, "a") as z:
                z.writestr("data/elevation.tif", b"duplicate")
        with self.assertRaises(ValueError):
            extract(self.archive, "data/elevation.tif", self.root / "output")
