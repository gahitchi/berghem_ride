# SPDX-License-Identifier: GPL-3.0-only
import unittest
try:
    import shapely
    from osgeo import ogr
except ImportError:
    shapely=None

@unittest.skipIf(shapely is None,"optional geo dependencies unavailable")
class ZoneSceneryTests(unittest.TestCase):
    def fixture(self):
        from geo.dbgt_inspect import load_zone
        zone,digest=load_zone("colle-aperto-01")
        origin=[551210.,5061640.,0.]
        m={"detailed_zone":{"id":zone["id"],"manifest_sha256":digest,"reconstruction_accepted":False},
           "selection_bounds":zone["bounds"],"source_member_sha256":zone["source_member_sha256"],
           "origin_east_north_height":origin}
        return m,origin
    def test_legacy_selection_unchanged(self):
        from shapely.geometry import box
        from geo.zone_scenery import selection
        road=box(0,0,10,5)
        area,info=selection(road,5.,{},[0.,0.,0.])
        self.assertTrue(area.equals(road.buffer(5.)))
        self.assertEqual(info["mode"],"road_buffer")
    def test_zone_local_and_projected(self):
        from shapely.geometry import box
        from shapely.affinity import affine_transform
        from geo.zone_scenery import selection
        m,o=self.fixture()
        road=box(-100.,-10.,-80.,10.)
        area,info=selection(road,5.,m,o)
        self.assertTrue(area.covers(box(-90.,-100.,130.,120.)))
        self.assertTrue(area.covers(road.buffer(5.)))
        projected=affine_transform(road,[1,0,0,-1,o[0],o[1]])
        other,_=selection(projected,5.,m,o,projected=True)
        self.assertAlmostEqual(area.symmetric_difference(affine_transform(other,[1,0,0,-1,-o[0],o[1]])).area,0.,places=5)
        self.assertEqual(info["core_area_m2"],48400.)
    def test_reject_changed_zone(self):
        from shapely.geometry import box
        from geo.zone_scenery import selection
        m,o=self.fixture()
        m["detailed_zone"]["manifest_sha256"]="0"*64
        with self.assertRaises(ValueError):
            selection(box(0,0,1,1),5.,m,o)
        m,o=self.fixture()
        with self.assertRaises(ValueError):
            selection(box(0,0,1,1),5.,m,[0.,0.,0.])
