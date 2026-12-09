# SPDX-License-Identifier: GPL-3.0-only
import tempfile
import unittest
import zipfile
from pathlib import Path
from geo.archive import digest
from geo.asc_audit import audit, inspect_tile

def asc(x=550000,y=5060000,step=1,values="200.125 201\n202 -9999"):
    return f"ncols 2\nnrows 2\nxllcorner {x}\nyllcorner {y}\ncellsize {step}\nNODATA_value -9999\n{values}\n"

class AscTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.z=self.root/"source.zip"
    def archive(self, second_x=550002, second_step=1):
        with zipfile.ZipFile(self.z,"w") as z:
            z.writestr("a.ASC",asc())
            z.writestr("b.ASC",asc(x=second_x,step=second_step))
    def test_mask_and_precision(self):
        self.archive()
        r=audit(self.z,digest(self.z),expected_tiles=2)
        self.assertEqual(r["valid_cells"],6)
        self.assertEqual(r["nodata_cells"],2)
        self.assertEqual(r["source_min"],200.125)
        self.assertEqual(r["source_max"],202)
        self.assertEqual(r["overlapping_tile_extents"],[])
        self.assertFalse(r["geometry_validated"])
        self.assertFalse(r["world_compiler_admitted"])
        self.assertIsNone(r["tiles"][0]["embedded_crs"])
    def test_hash(self):
        self.archive()
        with self.assertRaises(ValueError): audit(self.z,"0"*64)
    def test_misalignment(self):
        self.archive(second_x=550001.5)
        with self.assertRaises(ValueError): audit(self.z,digest(self.z))
    def test_spacing(self):
        self.archive(second_step=2)
        with self.assertRaises(ValueError): audit(self.z,digest(self.z))
    def test_overlap_report(self):
        self.archive(second_x=550001)
        r=audit(self.z,digest(self.z))
        self.assertEqual(r["overlapping_tile_extents"][0]["area_grid_units_squared"],2)
    def test_tile_count(self):
        self.archive()
        with self.assertRaises(ValueError): audit(self.z,digest(self.z),expected_tiles=19)
    def test_budget(self):
        self.archive()
        with self.assertRaises(ValueError): audit(self.z,digest(self.z),max_total_bytes=10)
    def test_cell_budget(self):
        p=self.root/"a.asc";p.write_text(asc())
        with self.assertRaises(ValueError): inspect_tile(p,max_cells=3)
