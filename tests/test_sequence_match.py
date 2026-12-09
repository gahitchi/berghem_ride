# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.sequence_match import alternatives,solve,transition,audit
from geo.ordered_profile import SourceGraph,SECTION_ORDER
from geo.road_reference import Index

X,Y=550000,5061000
def p(x,y=0,z=250):return [X+x,Y+y,z]
def feature(oid,points):
    return dict(attributes={"OBJECTID":oid},geometry={"paths":[points]})
def middle():
    sections=[]
    for i,k in enumerate(SECTION_ORDER):
        a,b=p(i*10)[:2],p(i*10+10)[:2]
        sections.append(dict(street=k,edges=[dict(from_xy=a,to_xy=b,length_m=10,source_edges=[{"objectid":i}])],
            edge_count=1,start_xy=a,end_xy=b,length_m=10,entire_street_traversed=True))
    return dict(sections=sections,subtotal_horizontal_m=40)

class SequenceTests(unittest.TestCase):
    def test_select_connected_alternative(self):
        index=Index([feature(1,[p(0,.3),p(10,.3)]),feature(2,[p(4,0,260),p(6,0,260)])])
        graph=SourceGraph(index)
        samples=[]
        for x in (0,5,10):
            point=p(x)[:2];options,n=alternatives(index,graph,point,(1,0))
            samples.append(("road",x,point,options,n))
        selected=solve(graph,samples)
        self.assertEqual([r[0]["source_id"] for r in selected],[1,1,1])
    def test_no_bridge(self):
        r=audit(middle(),[feature(1,[p(0),p(19)]),feature(2,[p(21),p(40)])])
        self.assertFalse(r["complete_source_graph_hypothesis"])
        self.assertGreater(r["disconnected_junctions"],0)
        self.assertFalse(r["physical_connectivity_verified"])
    def test_interior_gap_reduces_length(self):
        r=audit(middle(),[feature(1,[p(0),p(13)]),feature(2,[p(17),p(40)])])
        self.assertLess(r["connected_hypothesis_m"],40)
        self.assertFalse(r["complete_source_graph_hypothesis"])
    def test_complete(self):
        r=audit(middle(),[feature(1,[p(0),p(10),p(20),p(30),p(40)])])
        self.assertEqual(r["connected_hypothesis_m"],40)
        self.assertEqual(len(r["junctions"]),3)
        self.assertTrue(r["complete_source_graph_hypothesis"])
        self.assertFalse(r["world_compiler_admitted"])
    def test_missing_height(self):
        index=Index([feature(1,[p(0,z=0),p(10,z=0)])])
        self.assertEqual(alternatives(index,SourceGraph(index),p(5)[:2],(1,0)),([None],0))
    def test_grade_not_optimized(self):
        r=audit(middle(),[feature(1,[p(0),p(40,z=270)])])
        self.assertEqual(r["interval_counts"]["connected_large_gradient"],8)
        self.assertFalse(r["grade_used_for_selection"])
    def test_stationary_rejected(self):
        index=Index([feature(1,[p(0),p(1)])]);graph=SourceGraph(index)
        a=alternatives(index,graph,p(1)[:2],(1,0))[0][0]
        self.assertEqual(transition(graph,a,a,5)[0],"insufficient_source_progress")
