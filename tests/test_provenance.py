# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import tempfile
import unittest
from pathlib import Path
from geo.provenance import verify

class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "fixture"
        self.path.write_bytes(b"synthetic fixture")
        self.m = dict(id="fixture", url="https://example.invalid/data", provider="synthetic",
                      version="1", survey_date="unknown", retrieved_date="2026-12-09",
                      sha256=hashlib.sha256(self.path.read_bytes()).hexdigest(),
                      crs="EPSG:25832", vertical_datum="synthetic",
                      license="CC0-1.0", attribution="fixture",
                      accuracy_statement="not surveyed", release_rights="redistributable")
    def test_valid(self):
        r = verify(self.m, self.path)
        self.assertTrue(r["checksum_verified"])
        self.assertFalse(r["geometry_validated"])
    def test_tamper(self):
        self.path.write_bytes(b"changed")
        with self.assertRaises(ValueError): verify(self.m, self.path)
    def test_missing(self):
        del self.m["crs"]
        with self.assertRaises(ValueError): verify(self.m, self.path)
    def test_unknown_rights(self):
        self.m["release_rights"] = "unknown"
        with self.assertRaises(ValueError): verify(self.m, self.path)
    def test_local_only(self):
        self.m["release_rights"] = "local_only"
        self.assertEqual(verify(self.m, self.path)["release_rights"], "local_only")
    def test_invalid_hash(self):
        self.m["sha256"] = "not-a-hash"
        with self.assertRaises(ValueError): verify(self.m, self.path)

if __name__ == "__main__":
    unittest.main()
