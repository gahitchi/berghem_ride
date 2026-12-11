# SPDX-License-Identifier: GPL-3.0-only
import unittest
from shapely.geometry import box
from geo.br01_pedestrian_overlay import conflicts,footprint
from geo.world_mesh import Mesh

class PedestrianTest(unittest.TestCase):
    def test_overlap_rejects_all_participants(self):
        road=box(0,0,10,2)
        shapes=[box(0,2,2,3),box(1,2.5,3,4),box(4,1,6,3),box(7,2,8,3)]
        bad=conflicts(shapes,road)
        self.assertEqual(set(bad),{0,1,2})
        self.assertEqual(bad[0][0]["other"],1)
        self.assertEqual(bad[2][0]["other"],"road")
        self.assertAlmostEqual(bad[2][0]["area_m2"],2.)
    def test_footprint_local_xz(self):
        q=Mesh((100.,200.,0.),((0.,2.,0.,0),(0.,3.,1.,1),(1.,4.,0.,2)),((0,1,2,0,0),))
        self.assertAlmostEqual(footprint(q).area,.5)
    def test_touch_is_not_overlap(self):
        self.assertEqual(conflicts([box(0,1,1,2),box(1,1,2,2)],box(0,0,2,1)),{})
