# SPDX-License-Identifier: GPL-3.0-only
import unittest
try:
    import shapely
except ImportError:
    shapely=None

@unittest.skipIf(shapely is None,"optional geo dependencies unavailable")
class GroundPlanTests(unittest.TestCase):
    def test_partition_preserves_all_classes_and_conflicts(self):
        from tools.c04.ground_plan import partition
        from shapely.geometry import box
        rows=[("road:1","road",box(0,0,6,5)),("ped:2","pedestrian",box(5,0,8,5)),
              ("building:3","building_base",box(2,7,5,9))]
        cells,r=partition(rows,(0,0,10,10))
        self.assertEqual(r["missing_area_m2"],0)
        self.assertEqual(r["overlap_area_m2"],0)
        self.assertEqual(r["area_by_class_m2"],{"road":25.,"pedestrian":10.,"building_base":6.,"conflict":5.,"unclassified":54.})
        self.assertEqual(r["conflicts"][0]["sources"],["ped:2","road:1"])
        self.assertFalse(r["production_admitted"])
    def test_precision_reports_changed_input(self):
        from tools.c04.ground_plan import partition
        from shapely.geometry import box
        rows=[("r","road",box(0,0,5.0002,5)),("p","pedestrian",box(4.9998,0,8,5))]
        _,exact=partition(rows,(0,0,10,10))
        _,rounded=partition(rows,(0,0,10,10),.001)
        self.assertGreater(exact["area_by_class_m2"]["conflict"],0)
        self.assertNotIn("conflict",rounded["area_by_class_m2"])
        self.assertGreater(rounded["sum_source_precision_symmetric_difference_m2"],0)
    def test_refuse_duplicate_source_keys(self):
        from tools.c04.ground_plan import partition
        from shapely.geometry import box
        with self.assertRaises(ValueError):
            partition([("x","road",box(0,0,2,2)),("x","pedestrian",box(3,3,4,4))],(0,0,10,10))
