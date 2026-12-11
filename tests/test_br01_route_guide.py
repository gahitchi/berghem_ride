# SPDX-License-Identifier: GPL-3.0-only
import unittest
from shapely.geometry import LineString,box
from geo.br01_route_guide import build_guide

class GuideTest(unittest.TestCase):
    def test_projected_local_coordinates_and_gap(self):
        path=LineString([(100.,200.),(110.,200.),(110.,190.)])
        r=build_guide(path,(100.,200.,30.),15.,box(-1,-1,11,5))
        self.assertEqual(r["points_xz_m"],[(0.,0.),(10.,0.),(10.,10.)])
        self.assertAlmostEqual(r["length_m"],20.)
        self.assertAlmostEqual(r["xy_covered_m"],15.)
        self.assertTrue(r["segments"][0]["covered"])
        self.assertFalse(r["segments"][1]["covered"])
        self.assertFalse(r["continuous_ride_verified"])
    def test_over_budget(self):
        with self.assertRaises(ValueError):
            build_guide(LineString([(0,0),(501,0)]),(0,0,0),0,box(0,-1,501,1))
