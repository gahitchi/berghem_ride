# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.ordered_profile import SourceGraph,build_profile,section_path,SECTION_ORDER
from geo.road_reference import Index
from geo.road_profile import matched_sample
X,Y=550000,5061000
def p(x,z=250):return [X+x,Y,z]
def feature(oid,points):
    return dict(attributes={"OBJECTID":oid},geometry={"paths":[points]})
def location(index,graph,x):
    point=p(x)[:2]
    return graph.location(point,matched_sample(index,point,0,(1,0)))
def middle():
    sections=[]
    for i,k in enumerate(SECTION_ORDER):
        a,b=p(i*10)[:2],p(i*10+10)[:2]
        sections.append(dict(street=k,edges=[dict(from_xy=a,to_xy=b,length_m=10,source_edges=[{"objectid":i}])],
            edge_count=1,start_xy=a,end_xy=b,length_m=10,entire_street_traversed=True))
    return dict(sections=sections,subtotal_horizontal_m=40)
class OrderedTests(unittest.TestCase):
    def test_exact_xyz_join(self):
        i=Index([feature(1,[p(0),p(5)]),feature(2,[p(5),p(10)])])
        g=SourceGraph(i)
        self.assertAlmostEqual(g.distance(location(i,g,2),location(i,g,8),10),6)
    def test_vertical_separation(self):
        i=Index([feature(1,[p(0),p(5)]),feature(2,[p(5,260),p(10,260)])])
        g=SourceGraph(i)
        self.assertIsNone(g.distance(location(i,g,1),location(i,g,9),20))
    def test_no_snap(self):
        i=Index([feature(1,[p(0),p(4.99)]),feature(2,[p(5),p(10)])])
        g=SourceGraph(i)
        self.assertIsNone(g.distance(location(i,g,1),location(i,g,9),20))
    def test_limit(self):
        i=Index([feature(1,[p(0),p(10)])]);g=SourceGraph(i)
        self.assertIsNone(g.distance(location(i,g,1),location(i,g,9),3))
    def test_complete_ordered_profile(self):
        r=build_profile(middle(),[feature(1,[p(0),p(10),p(20),p(30),p(40)])])
        self.assertEqual(r["total_horizontal_length_m"],40)
        self.assertEqual(r["connected_candidate_length_m"],40)
        self.assertEqual(len(r["junctions"]),3)
        self.assertTrue(all(j["source_connection_candidate"] for j in r["junctions"]))
        self.assertFalse(r["continuous_physical_road_verified"])
    def test_gap_not_filled(self):
        r=build_profile(middle(),[feature(1,[p(0),p(10)])])
        self.assertLess(r["connected_candidate_length_m"],40)
        self.assertIsNone(r["sections"][-1]["samples"][-1]["candidate_z"])
    def test_no_truncated_mura(self):
        m=middle();m["sections"][0]["entire_street_traversed"]=False
        with self.assertRaises(ValueError):build_profile(m,[feature(1,[p(0),p(40)])])
    def test_edge_length(self):
        s=middle()["sections"][0];s["edges"][0]["length_m"]=9
        with self.assertRaises(ValueError):section_path(s)
