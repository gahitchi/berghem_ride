# SPDX-License-Identifier: GPL-3.0-only
import unittest
try:
    import shapely
except ImportError:
    shapely=None

@unittest.skipIf(shapely is None,"optional geo dependencies unavailable")
class PedestrianSupportTests(unittest.TestCase):
    def test_feature_rejection_is_atomic(self):
        from geo.br01_environment import select_support
        from geo.world_mesh import Mesh
        q=Mesh((0.,0.,0.),((0.,0.,0.,0),(0.,0.,1.,1),(1.,0.,0.,2),
            (2.,0.,0.,3),(2.,0.,1.,4),(3.,1.,0.,5)),((0,1,2,0,0),(3,4,5,0,1)),2)
        rows=[{"feature_id":i,"source_part":0,"vertex_start":i*3,"vertex_count":3,
               "triangle_start":i,"triangle_count":1} for i in range(2)]
        v,t,s,r=select_support(q,rows)
        self.assertEqual(len(v),3)
        self.assertEqual(len(t),1)
        self.assertEqual(s[0]["feature_id"],0)
        self.assertEqual(r[0]["feature_id"],1)
        rows[1]["vertex_start"]=0
        with self.assertRaises(ValueError):
            select_support(q,rows)
