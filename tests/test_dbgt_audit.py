# SPDX-License-Identifier: GPL-3.0-only
import tempfile
import unittest
from pathlib import Path
import zipfile
from osgeo import ogr,osr
from geo.archive import digest
from geo.dbgt_audit import audit

class DBGTLayerTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.gpkg=self.root/"dbgt.gpkg"
        ds=ogr.GetDriverByName("GPKG").CreateDataSource(str(self.gpkg))
        srs=osr.SpatialReference()
        srs.ImportFromEPSG(7791)
        l=ds.CreateLayer("synthetic_roads",srs,ogr.wkbLineString25D)
        l.CreateField(ogr.FieldDefn("id",ogr.OFTInteger))
        f=ogr.Feature(l.GetLayerDefn())
        f.SetField("id",1)
        geom=ogr.CreateGeometryFromWkt("LINESTRING Z (550000 5060000 200,550001 5060001 201)")
        f.SetGeometry(geom)
        self.assertEqual(l.CreateFeature(f),0)
        f=None
        l=None
        ds=None
        self.z=self.root/"source.zip"
        with zipfile.ZipFile(self.z,"w") as z:z.write(self.gpkg,"dbgt.gpkg")
        self.rec=dict(archive_sha256=digest(self.z),archive_acquired=True)
    def test_schema(self):
        r=audit(self.z,self.rec)
        self.assertEqual(r["layer_count"],1)
        self.assertEqual(r["feature_count_sum"],1)
        self.assertTrue(r["layers"][0]["has_z"])
        self.assertIn("EPSG:7791",r["crs_authorities"])
        self.assertFalse(r["geometry_validated"])
    def test_hash(self):
        self.rec["archive_sha256"]="0"*64
        with self.assertRaises(ValueError):audit(self.z,self.rec)
    def test_budget(self):
        with self.assertRaises(ValueError):audit(self.z,self.rec,max_bytes=10)
    def test_ambiguous(self):
        with zipfile.ZipFile(self.z,"a") as z:z.write(self.gpkg,"other/dbgt.gpkg")
        self.rec["archive_sha256"]=digest(self.z)
        with self.assertRaises(ValueError):audit(self.z,self.rec)
