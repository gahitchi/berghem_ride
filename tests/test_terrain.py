# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import tempfile
import unittest
from pathlib import Path
from osgeo import gdal, osr
import numpy as np
from geo.terrain import inspect

class TerrainTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path = Path(t.name) / "terrain.tif"
        self.m = dict(id="synthetic", url="https://example.invalid/fixture", provider="synthetic",
                      version="1", survey_date="unknown", retrieved_date="2026-12-09",
                      crs="EPSG:25832", vertical_datum="synthetic", license="CC0-1.0",
                      attribution="fixture", accuracy_statement="synthetic", release_rights="redistributable")
    def raster(self, epsg=25832, missing=False, unit="m"):
        d = gdal.GetDriverByName("GTiff").Create(str(self.path), 2, 2, 1, gdal.GDT_Float32)
        s = osr.SpatialReference(); s.ImportFromEPSG(epsg)
        d.SetSpatialRef(s); d.SetGeoTransform((550000,1,0,5060000,0,-1))
        b = d.GetRasterBand(1); b.SetUnitType(unit); b.SetNoDataValue(-9999)
        b.WriteArray(np.array([[200,201],[202,-9999 if missing else 203]], dtype=np.float32))
        b = None; d = None
        self.m["sha256"] = hashlib.sha256(self.path.read_bytes()).hexdigest()
    def test_metric(self):
        self.raster()
        r = inspect(self.m, self.path)
        self.assertEqual((r["minimum_m"],r["maximum_m"]),(200,203))
        self.assertEqual(r["geotransform"][1],1)
        self.assertFalse(r["geometry_validated"])
    def test_nodata(self):
        self.raster(missing=True)
        with self.assertRaises(ValueError): inspect(self.m, self.path)
    def test_crs_mismatch(self):
        self.raster(epsg=32632)
        with self.assertRaises(ValueError): inspect(self.m, self.path)
    def test_units(self):
        self.raster(unit="ft")
        with self.assertRaises(ValueError): inspect(self.m, self.path)
    def test_bound(self):
        self.raster()
        with self.assertRaises(ValueError): inspect(self.m, self.path,max_pixels=3)
