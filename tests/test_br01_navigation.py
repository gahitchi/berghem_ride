# SPDX-License-Identifier: GPL-3.0-only
import unittest
from shapely.geometry import Polygon, LineString
from geo.br01_navigation import plan, graph, reachable, simplify
from geo.br01_native_motion import fixture_payload
from geo.world_mesh import decode, Mesh


def rectangles(bounds):
    vertices=[];triangles=[]
    for part,(a,b,c,d) in enumerate(bounds):
        i=len(vertices)
        vertices.extend([(a,0.,c,i),(a,0.,d,i+1),(b,0.,c,i+2),(b,0.,d,i+3)])
        triangles.extend([(i,i+1,i+2,0,part),(i+2,i+1,i+3,0,part)])
    return Mesh((0.,0.,0.),tuple(vertices),tuple(triangles))


class RegionalNavigation(unittest.TestCase):
    def test_supported_multi_part_route(self):
        result=plan(decode(fixture_payload()),[0.,0.,1.,0.])
        r=result["route"]
        self.assertIsNotNone(r)
        self.assertGreaterEqual(r["length_m"],20.)
        self.assertEqual(r["source_part_indices"],[0,1])
        self.assertEqual(r["centerline_audit"]["interval_totals_m"]["gap"],0.)
        self.assertFalse(result["physical_route_verified"])

    def test_disconnected_large_component_not_reachable(self):
        mesh=rectangles([(-10.,10.,-5.,5.),(20.,100.,-5.,5.)])
        r=plan(mesh,[0.,0.,1.,0.])
        self.assertIsNone(r["route"])

    def test_narrow_neck_not_a_clearance_connection(self):
        mesh=rectangles([(-10.,10.,-5.,5.),(10.,15.,-.2,.2),(15.,100.,-5.,5.)])
        r=plan(mesh,[0.,0.,1.,0.])
        self.assertIsNone(r["route"])

    def test_navigation_graph_respects_courtyard_hole(self):
        p=Polygon([(-5,-5),(15,-5),(15,5),(-5,5)],
                  holes=[[(2,-2),(8,-2),(8,2),(2,2)]])
        faces,centers,adj=graph(p)
        distance,_=reachable(adj,0,0.)
        self.assertEqual(len(distance),len(faces))
        for i,neighbors in enumerate(adj):
            for j,_,portal in neighbors:
                self.assertTrue(p.covers(LineString([centers[i],portal,centers[j]])))
        points=simplify(p,[(0.,0.),(0.,3.),(10.,3.),(10.,0.)])
        self.assertTrue(p.covers(LineString(points)))
        self.assertGreater(len(points),2)
