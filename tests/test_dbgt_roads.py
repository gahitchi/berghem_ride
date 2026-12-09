# SPDX-License-Identifier: GPL-3.0-only
import unittest
from osgeo import ogr
from geo.dbgt_roads import lines,inspect,srs
from geo.san_vigilio import PRIMARY

class DBRoadTests(unittest.TestCase):
    def test_multiline(self):
        g=ogr.CreateGeometryFromWkt("MULTILINESTRING Z ((550000 5061000 250,550010 5061000 251),(550010 5061000 251,550020 5061000 252))")
        self.assertEqual(len(list(lines(g))),2)
    def test_no_z(self):
        g=ogr.CreateGeometryFromWkt("LINESTRING (550000 5061000,550010 5061000)")
        with self.assertRaises(ValueError):list(lines(g))
    def test_actual_source_adapter(self):
        ds=ogr.GetDriverByName("Memory").CreateDataSource("fixture")
        l=ds.CreateLayer("EL_STR",srs(7791),ogr.wkbLineString25D)
        f=ogr.Feature(l.GetLayerDefn())
        f.SetGeometry(ogr.CreateGeometryFromWkt("LINESTRING Z (550000 5061000 250,550010 5061000 251)"))
        self.assertEqual(l.CreateFeature(f),0)
        paths={k:[[[550000,5061000,0],[550010,5061000,0]]] for k in PRIMARY}
        r=inspect(ds,paths)
        self.assertEqual(r["road_elements"],1)
        self.assertEqual(r["street_coverage"][PRIMARY[0]]["matched_within_5m"],3)
        self.assertTrue(r["source_z_preserved"])
        self.assertFalse(r["road_elevation_validated"])
