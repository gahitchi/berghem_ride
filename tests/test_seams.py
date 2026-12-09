# SPDX-License-Identifier: GPL-3.0-only
import tempfile
import unittest
import zipfile
from pathlib import Path
from geo.archive import digest
from geo.asc_audit import audit
from geo.seams import audit_seams

def asc(x, values):
    return f"ncols 2\nnrows 2\nxllcorner {x}\nyllcorner 5060000\ncellsize 1\nNODATA_value -9999\n{values}\n"

class SeamTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.z=Path(t.name)/"test.zip"
    def build(self,right="201 204\n203 205",offset=1):
        with zipfile.ZipFile(self.z,"w") as z:
            z.writestr("a.asc",asc(550000,"200 201\n202 203"))
            z.writestr("b.asc",asc(550000+offset,right))
        return audit(self.z,digest(self.z))
    def test_exact(self):
        r=audit_seams(self.z,self.build())
        self.assertEqual(r["both_valid"],2)
        self.assertTrue(r["shared_valid_samples_match_exactly"])
        self.assertFalse(r["world_compiler_admitted"])
    def test_conflict(self):
        r=audit_seams(self.z,self.build("201.25 204\n203 205"))
        self.assertEqual(r["differing_valid_samples"],1)
        self.assertEqual(r["max_abs_difference_source_units"],0.25)
        self.assertFalse(r["no_overlap_conflicts"])
    def test_mask(self):
        r=audit_seams(self.z,self.build("201 204\n-9999 205"))
        self.assertEqual(r["mask_disagreements"],1)
        self.assertEqual(r["only_a_valid"],1)
        self.assertEqual(r["differing_valid_samples"],0)
    def test_disjoint(self):
        r=audit_seams(self.z,self.build(offset=2))
        self.assertEqual(r["pair_count"],0)
        self.assertFalse(r["shared_valid_samples_match_exactly"])
    def test_budget(self):
        rec=self.build()
        with self.assertRaises(ValueError):audit_seams(self.z,rec,max_overlap_cells=1)
    def test_bad_receipt(self):
        rec=self.build()
        rec["tiles"][0]["sha256"]="0"*64
        with self.assertRaises(ValueError):audit_seams(self.z,rec)
