# SPDX-License-Identifier: GPL-3.0-only
import unittest
from osgeo import ogr
from geo.road_surfaces import transverse_span,boundary_inventory
def poly(wkt):return ogr.CreateGeometryFromWkt(wkt)
class RoadSurfaceTests(unittest.TestCase):
    def test_asymmetric_span(self):
        g=poly("POLYGON ((-5 -3,5 -3,5 4,-5 4,-5 -3))")
        r=transverse_span(g,(0,0),(0,1))
        self.assertAlmostEqual(r["span_m"],7)
        self.assertEqual((r["left_m"],r["right_m"]),(3,4))
    def test_outside(self):
        g=poly("POLYGON ((0 0,10 0,10 10,0 10,0 0))")
        self.assertIsNone(transverse_span(g,(-1,5),(0,1)))
        self.assertIsNone(transverse_span(g,(0,5),(0,1)))
    def test_truncated(self):
        g=poly("POLYGON ((-50 -50,50 -50,50 50,-50 50,-50 -50))")
        self.assertEqual(transverse_span(g,(0,0),(0,1))["status"],"truncated")
    def test_hole_not_bridged(self):
        g=poly("POLYGON ((-10 -10,10 -10,10 10,-10 10,-10 -10),(-1 2,1 2,1 4,-1 4,-1 2))")
        r=transverse_span(g,(0,0),(0,1))
        self.assertAlmostEqual(r["span_m"],12)
    def test_z_inventory(self):
        g=poly("POLYGON Z ((0 0 250,5 0 251,5 5 252,0 5 253,0 0 250))")
        r=boundary_inventory(g)
        self.assertEqual(r["nonzero_z_vertices"],5)
        self.assertEqual(r["source_z_max"],253)
    def test_2d_not_elevated(self):
        g=poly("POLYGON ((0 0,5 0,5 5,0 5,0 0))")
        self.assertEqual(boundary_inventory(g)["nonzero_z_vertices"],0)
