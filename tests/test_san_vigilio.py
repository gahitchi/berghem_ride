# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.san_vigilio import audit,path_metrics

def feature(i,name):
    return {"attributes":{"OBJECTID":i,"comune":"BERGAMO","toponimo":name,"Codice":str(i)},
            "geometry":{"paths":[[[550000,5061000,400],[550003,5061004,401]]]}}
def response(*features):
    return {"geometryType":"esriGeometryPolyline","spatialReference":{"wkid":32632},"hasZ":True,"features":list(features)}
class SanVigilioTests(unittest.TestCase):
    def test_grade(self):
        r=path_metrics([[550000,5061000,400],[550003,5061004,401]])
        self.assertEqual(r["horizontal_length_m"],5)
        self.assertEqual(r["max_segment_absolute_grade_percent"],20)
    def test_targets(self):
        r=audit(response(feature(1,"VIA SAN VIGILIO"),feature(2,"VIA AL CASTELLO"),feature(3,"SALITA SAN VIGILIO")))
        self.assertTrue(r["target_streets_present"])
        self.assertEqual(len(r["street_summaries"]),2)
        self.assertFalse(r["route_connectivity_verified"])
        self.assertFalse(r["world_compiler_admitted"])
    def test_missing(self):
        self.assertFalse(audit(response(feature(1,"VIA SAN VIGILIO")))["target_streets_present"])
    def test_wrong_crs(self):
        d=response(feature(1,"VIA SAN VIGILIO"));d["spatialReference"]["wkid"]=3857
        with self.assertRaises(ValueError):audit(d)
    def test_missing_z(self):
        d=response(feature(1,"VIA SAN VIGILIO"));d["hasZ"]=False
        with self.assertRaises(ValueError):audit(d)
    def test_truncated(self):
        d=response(feature(1,"VIA SAN VIGILIO"));d["exceededTransferLimit"]=True
        with self.assertRaises(ValueError):audit(d)
    def test_invalid_vertex(self):
        with self.assertRaises(ValueError):path_metrics([[550000,5061000,400],[550003,5061004,float("nan")]])
    def test_duplicate(self):
        with self.assertRaises(ValueError):audit(response(feature(1,"VIA SAN VIGILIO"),feature(1,"VIA AL CASTELLO")))
