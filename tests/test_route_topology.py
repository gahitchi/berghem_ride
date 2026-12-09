# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.route_topology import graph,road_summary,shortest,audit,tree_path
X,Y=551200,5061650
def p(x,y=0):return [X+x,Y+y,0]
def row(name,oid,pts):return (name,oid,0,pts)
def feature(name,oid,pts):
    return {"attributes":{"OBJECTID":oid,"comune":"BERGAMO","toponimo":name,"Codice":str(oid)},
            "geometry":{"paths":[pts]}}
def response(*features):
    return {"geometryType":"esriGeometryPolyline","spatialReference":{"wkid":32632},"hasZ":True,"features":list(features)}
class TopologyTests(unittest.TestCase):
    def test_chain(self):
        r=road_summary([[p(0),p(5)],[p(5),p(10)]])
        self.assertTrue(r["single_simple_chain"])
        self.assertEqual(r["unique_horizontal_length_m"],10)
    def test_duplicate_edge(self):
        r=road_summary([[p(0),p(5)],[p(5),p(0)]])
        self.assertEqual(r["duplicate_edges"],1)
        self.assertEqual(r["unique_horizontal_length_m"],5)
    def test_disconnected_no_snap(self):
        r=road_summary([[p(0),p(5)],[p(5.001),p(10)]])
        self.assertEqual(r["connected_components"],2)
        self.assertFalse(r["single_simple_chain"])
    def test_branch(self):
        r=road_summary([[p(0),p(5),p(10)],[p(5),p(5,5)]])
        self.assertFalse(r["single_simple_chain"])
    def test_real_edges_only(self):
        adj,e,_=graph([row("LARGO",1,[p(0),p(4,3),p(8,3)])])
        r=shortest(adj,e,[tuple(p(0)[:2])],[tuple(p(8,3)[:2])])
        self.assertEqual(r["length_m"],9)
        self.assertEqual(r["edge_count"],2)
        self.assertFalse(r["physical_connectivity_verified"])
    def test_no_bridge_gap(self):
        adj,e,_=graph([row("LARGO",1,[p(0),p(4)]),row("OTHER",2,[p(4.01),p(8)])])
        self.assertIsNone(shortest(adj,e,[tuple(p(0)[:2])],[tuple(p(8)[:2])]))
    def test_limit(self):
        adj,e,_=graph([row("LARGO",1,[p(0),p(100)])])
        self.assertIsNone(shortest(adj,e,[tuple(p(0)[:2])],[tuple(p(100)[:2])],max_length=99))
    def test_full_mura_and_connector(self):
        names=response(feature("VIALE VITTORIO EMANUELE II",1,[p(-5),p(0)]),
            feature("VIALE DELLE MURA",2,[p(0),p(10)]),
            feature("VIA BELTRAMI COSTANTINO",3,[p(20),p(30)]),
            feature("VIA CAVAGNIS FELICE",4,[p(30),p(40)]),
            feature("VIA SAN VIGILIO",5,[p(40),p(50)]))
        local=response(feature("LARGO COLLE APERTO",6,[p(10),p(15),p(20)]))
        r=audit(names,local)
        self.assertTrue(r["whole_mura_simple_chain"])
        self.assertEqual(r["colle_aperto_connector"]["length_m"],10)
        self.assertEqual(r["colle_aperto_connector"]["street_names"],["LARGO COLLE APERTO"])
        self.assertFalse(r["route_connectivity_verified"])
    def test_incomplete_mura_not_shortened(self):
        names=response(feature("VIALE VITTORIO EMANUELE II",1,[p(-5),p(5)]),
            feature("VIALE DELLE MURA",2,[p(0),p(5),p(10)]),
            feature("VIA BELTRAMI COSTANTINO",3,[p(20),p(30)]),
            feature("VIA CAVAGNIS FELICE",4,[p(30),p(40)]),
            feature("VIA SAN VIGILIO",5,[p(40),p(50)]))
        r=audit(names,response(feature("LARGO COLLE APERTO",6,[p(10),p(20)])))
        self.assertEqual(r["mura_exit_candidates"],[])
        self.assertIsNone(r["colle_aperto_connector"])
    def test_branch_accounted_not_traversed(self):
        rows=[row("CAVAGNIS",1,[p(0),p(5),p(10)]),row("CAVAGNIS",2,[p(5),p(5,3)])]
        r=tree_path(rows,tuple(p(0)[:2]),tuple(p(10)[:2]))
        self.assertEqual(r["length_m"],10)
        self.assertEqual(r["unused_source_length_m"],3)
        self.assertEqual(r["total_unique_street_length_m"],13)
        self.assertFalse(r["entire_street_traversed"])
        self.assertEqual(r["unused_source_edges"][0]["source_edges"][0]["objectid"],2)
    def test_cycle_not_unique(self):
        rows=[row("CAVAGNIS",1,[p(0),p(5),p(5,5),p(0)])]
        self.assertIsNone(tree_path(rows,tuple(p(0)[:2]),tuple(p(5)[:2])))
    def test_ordered_middle(self):
        names=response(feature("VIALE VITTORIO EMANUELE II",1,[p(-5),p(0)]),
            feature("VIALE DELLE MURA",2,[p(0),p(10)]),
            feature("VIA BELTRAMI COSTANTINO",3,[p(20),p(30)]),
            feature("VIA CAVAGNIS FELICE",4,[p(30),p(40)]),
            feature("VIA SAN VIGILIO",5,[p(40),p(50)]))
        r=audit(names,response(feature("LARGO COLLE APERTO",6,[p(10),p(20)])))
        m=r["ordered_middle_candidate"]
        self.assertEqual(m["subtotal_horizontal_m"],40)
        self.assertEqual([s["street"] for s in m["sections"]],["viale_delle_mura","largo_colle_aperto","via_costantino_beltrami","via_felice_cavagnis"])
        self.assertTrue(m["sections"][0]["entire_street_traversed"])
        self.assertFalse(m["route_fully_defined"])
