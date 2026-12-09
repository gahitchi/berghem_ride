# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import tempfile
import unittest
from pathlib import Path
from osgeo import ogr, osr
from geo.vector import inspect

class VectorTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path=Path(t.name)/"roads.gpkg"
        self.m=dict(id="fixture",url="https://example.invalid/fixture",provider="synthetic",
                    version="1",survey_date="unknown",retrieved_date="2026-12-09",
                    crs="EPSG:25832",vertical_datum="synthetic",license="CC0-1.0",
                    attribution="fixture",accuracy_statement="synthetic",release_rights="redistributable")
    def create(self, epsg=25832, spatial=True):
        ds=ogr.GetDriverByName("GPKG").CreateDataSource(str(self.path))
        s=osr.SpatialReference(); s.ImportFromEPSG(epsg)
        if spatial:
            layer=ds.CreateLayer("roads",s,ogr.wkbLineString)
            f=ogr.Feature(layer.GetLayerDefn())
            g=ogr.CreateGeometryFromWkt("LINESTRING (550000 5060000,550010 5060000)")
            f.SetGeometry(g)
            self.assertEqual(layer.CreateFeature(f),0)
            f=None
        else:
            layer=ds.CreateLayer("attributes",geom_type=ogr.wkbNone)
        layer=None; ds=None
        self.m["sha256"]=hashlib.sha256(self.path.read_bytes()).hexdigest()
    def test_inventory(self):
        self.create()
        r=inspect(self.m,self.path)
        self.assertEqual(r["layers"][0]["feature_count"],1)
        self.assertTrue(r["layers"][0]["crs_match"])
        self.assertEqual(r["layers"][0]["extent"],[550000,550010,5060000,5060000])
        self.assertFalse(r["geometry_validated"])
    def test_mismatch(self):
        self.create(32632)
        with self.assertRaises(ValueError): inspect(self.m,self.path)
    def test_geographic(self):
        self.create(4326); self.m["crs"]="EPSG:4326"
        with self.assertRaises(ValueError): inspect(self.m,self.path)
    def test_no_spatial(self):
        self.create(spatial=False)
        with self.assertRaises(ValueError): inspect(self.m,self.path)
    def test_layer_budget(self):
        self.create()
        with self.assertRaises(ValueError): inspect(self.m,self.path,max_layers=0)
