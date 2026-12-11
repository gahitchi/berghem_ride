# SPDX-License-Identifier: GPL-3.0-only
import unittest
try:
    import shapely
except ImportError:
    shapely=None

@unittest.skipIf(shapely is None,"optional geo dependencies unavailable")
class PavedTinTests(unittest.TestCase):
    def fixture(self,delta=0):
        from tools.c04.paved_tin import BOUNDS
        e,n,_,_=BOUNDS
        def feature(layer,fid,coords,offset):
            ring=[[e+x,n+y,370+.03*x+.02*y+offset] for x,y in coords]
            return {"layer":layer,"fid":fid,"original_polygon_rings_east_north_z":[[ring]]}
        return {"features":[feature("AC_VEI",1,[(10,10),(20,10),(20,20),(10,20),(10,10)],0),
                           feature("AC_PED",2,[(20,10),(23,10),(23,20),(20,20),(20,10)],delta)]}
    def test_shared_source_height_and_edges(self):
        from tools.c04.paved_tin import build
        from geo.world_mesh import decode
        raw,r=build(self.fixture())
        q=decode(raw)
        self.assertAlmostEqual(r["candidate_paved_area_m2"],130.)
        self.assertEqual(len(q.vertices),6)
        self.assertEqual(r["unpaired_interior_edges"],0)
        self.assertLess(r["sampled_original_tin_height_error_m"]["max"],.001)
        self.assertFalse(r["production_admitted"])
    def test_unresolved_vertical_step_not_smoothed(self):
        from tools.c04.paved_tin import build
        with self.assertRaisesRegex(ValueError,"incompatible source height"):
            build(self.fixture(.12))
