# SPDX-License-Identifier: GPL-3.0-only
import unittest
from osgeo import ogr
from geo.road_surfaces import transverse_span,boundary_inventory,boundary_height,boundary_pair
def poly(wkt):return ogr.CreateGeometryFromWkt(wkt)
class RoadSurfaceTests(unittest.TestCase):
    def test_asymmetric_span(self):
        g=poly("POLYGON ((-5 -3,5 -3,5 4,-5 4,-5 -3))")
        r=transverse_span(g,(0,0),(0,1))
        self.assertAlmostEqual(r["span_m"],7)
        self.assertEqual((r["left_m"],r["right_m"]),(4,3))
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
    def test_boundary_height_interpolation(self):
        g=poly("POLYGON Z ((-5 -3 250,5 -3 252,5 4 254,-5 4 252,-5 -3 250))")
        self.assertAlmostEqual(boundary_height(g,(0,-3))["source_z"],251)
        self.assertIsNone(boundary_height(g,(0,0))["source_z"])
    def test_boundary_pair(self):
        g=poly("POLYGON Z ((-5 -3 250,5 -3 252,5 4 254,-5 4 252,-5 -3 250))")
        flat=g.Clone();flat.FlattenTo2D()
        r=boundary_pair(g,(0,0),(0,1),transverse_span(flat,(0,0),(0,1)))
        self.assertEqual(r["left_minus_right_source_z"],2)
        self.assertAlmostEqual(r["boundary_chord_percent"],200/7)
        self.assertFalse(r["camber_verified"])
    def test_missing_z(self):
        g=poly("POLYGON Z ((0 0 0,10 0 250,10 10 250,0 10 250,0 0 0))")
        self.assertEqual(boundary_height(g,(5,0))["status"],"missing_boundary_z")
    def test_conflicting_z(self):
        g=poly("MULTIPOLYGON Z (((0 0 250,5 0 250,5 5 250,0 5 250,0 0 250)),((0 0 260,5 0 260,5 -5 260,0 -5 260,0 0 260)))")
        self.assertEqual(boundary_height(g,(2,0))["status"],"ambiguous_boundary_z")
    def test_hole_boundary(self):
        g=poly("POLYGON Z ((-10 -10 250,10 -10 250,10 10 250,-10 10 250,-10 -10 250),(-1 2 251,1 2 251,1 4 251,-1 4 251,-1 2 251))")
        flat=g.Clone();flat.FlattenTo2D()
        r=boundary_pair(g,(0,0),(0,1),transverse_span(flat,(0,0),(0,1)))
        self.assertEqual(r["left"]["source_z"],251)
        self.assertEqual(r["right"]["source_z"],250)
