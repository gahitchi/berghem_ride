# SPDX-License-Identifier: GPL-3.0-only
import unittest
from urllib.parse import urlsplit,parse_qs
from geo.road_reference import Index,batch_query,geometry_query
from geo.road_profile import matched_sample,profile
from geo.san_vigilio import PRIMARY
A=[550000,5061000,250];B=[550010,5061000,251]
def feature(oid=1,a=A,b=B):
    return {"attributes":{"OBJECTID":oid,"Sede":"a raso"},"geometry":{"paths":[[a,b]]}}
class ProfileTests(unittest.TestCase):
    def test_batch(self):
        q=parse_qs(urlsplit(batch_query([3,5])).query)
        self.assertEqual(q["where"],["OBJECTID IN (3,5)"])
        self.assertEqual(q["returnIdsOnly"],["false"])
        with self.assertRaises(ValueError):batch_query(["3 OR 1=1"])
    def test_perpendicular(self):
        i=Index([feature(a=[550005,5060995,250],b=[550005,5061005,251])])
        self.assertEqual(matched_sample(i,[550005,5061000],5,(1,0))["status"],"unmatched")
    def test_missing_z(self):
        i=Index([feature(a=[550000,5061000,0],b=[550010,5061000,0])])
        self.assertEqual(matched_sample(i,[550005,5061000],5,(1,0))["status"],"missing_z")
    def test_conflict(self):
        i=Index([feature(),feature(2,[550000,5061000,260],[550010,5061000,261])])
        self.assertEqual(matched_sample(i,[550005,5061000],5,(1,0))["status"],"ambiguous")
    def test_candidate(self):
        i=Index([feature()])
        self.assertEqual(matched_sample(i,[550005,5061000],5,(1,0))["candidate_z"],250.5)
    def test_grade(self):
        paths={k:[[A,B]] for k in PRIMARY}
        r=profile(paths,[feature()])
        p=r["profiles"][PRIMARY[0]][0]
        self.assertEqual(p["same_source_segment_grade_count"],2)
        self.assertAlmostEqual(p["max_abs_diagnostic_grade_percent"],10)
        self.assertFalse(r["continuous_route_verified"])
    def test_unmatched_no_fill(self):
        paths={k:[[A,[550030,5061000,0]]] for k in PRIMARY}
        p=profile(paths,[feature()])["profiles"][PRIMARY[0]][0]
        self.assertIsNone(p["samples"][-1]["candidate_z"])
        self.assertGreater(p["discontinuities"]["unresolved_sample"],0)
    def test_feature_change(self):
        paths={k:[[A,[550020,5061000,252]]] for k in PRIMARY}
        p=profile(paths,[feature(),feature(2,B,[550020,5061000,252])])["profiles"][PRIMARY[0]][0]
        self.assertGreater(p["discontinuities"]["source_feature_change"],0)
    def test_geometry_only_query(self):
        q=parse_qs(urlsplit(geometry_query([7],"geometry_only")).query)
        self.assertEqual(q["outFields"],["OBJECTID"])
        self.assertEqual(q["returnGeometry"],["true"])
        self.assertEqual(q["returnZ"],["true"])
        with self.assertRaises(ValueError):geometry_query([7],"unknown")
