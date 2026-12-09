# SPDX-License-Identifier: GPL-3.0-only
import tempfile
import unittest
import zipfile
from pathlib import Path
import numpy as np
from osgeo import gdal
from geo.archive import digest
from geo.asc_audit import audit
from geo.mosaic import compile_mosaic

def asc(x, values):
    return f"ncols 2\nnrows 2\nxllcorner {x}\nyllcorner 5060000\ncellsize 1\nNODATA_value -9999\n{values}\n"

class MosaicTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.z=self.root/"source.zip"
        self.out=self.root/"terrain.tif"
    def build(self,right="201 204\n-9999 205",offset=1):
        with zipfile.ZipFile(self.z,"w") as z:
            z.writestr("a.asc",asc(550000,"200.125 201\n202 -9999"))
            z.writestr("b.asc",asc(550000+offset,right))
        return audit(self.z,digest(self.z))
    def test_exact(self):
        r=compile_mosaic(self.z,self.build(),self.out)
        self.assertEqual(r["unique_valid_cells"],5)
        self.assertEqual(r["duplicate_valid_cells_removed"],1)
        self.assertEqual(r["duplicate_nodata_cells_removed"],1)
        self.assertTrue(r["roundtrip_all_source_samples_exact"])
        self.assertFalse(r["world_compiler_admitted"])
        self.assertEqual(r["mosaic_sha256"],digest(self.out))
        ds=gdal.Open(str(self.out))
        self.assertIsNone(ds.GetSpatialRef())
        self.assertTrue(np.array_equal(ds.ReadAsArray(),np.array([[200.125,201,204],[202,np.nan,205]]),equal_nan=True))
    def test_elevation_conflict(self):
        with self.assertRaises(ValueError):compile_mosaic(self.z,self.build("201.25 204\n-9999 205"),self.out)
        self.assertFalse(self.out.exists())
    def test_mask_conflict(self):
        with self.assertRaises(ValueError):compile_mosaic(self.z,self.build("201 204\n203 205"),self.out)
        self.assertFalse(self.out.exists())
    def test_gap(self):
        r=compile_mosaic(self.z,self.build(offset=3),self.out)
        self.assertEqual(r["uncovered_cells"],2)
        self.assertEqual(r["nodata_cells"],4)
    def test_budget(self):
        with self.assertRaises(ValueError):compile_mosaic(self.z,self.build(),self.out,max_cells=5)
    def test_no_overwrite(self):
        self.out.write_bytes(b"keep")
        with self.assertRaises(ValueError):compile_mosaic(self.z,self.build(),self.out)
        self.assertEqual(self.out.read_bytes(),b"keep")
    def test_checksum(self):
        rec=self.build();rec["archive_sha256"]="0"*64
        with self.assertRaises(ValueError):compile_mosaic(self.z,rec,self.out)
