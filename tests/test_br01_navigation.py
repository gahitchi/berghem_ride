# SPDX-License-Identifier: GPL-3.0-only
import unittest
from shapely.geometry import Polygon, LineString
from geo.br01_navigation import plan, graph, reachable, simplify, directed_paths, turn_angles, guide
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

    def test_heading_aware_route_candidates(self):
        # A long corridor bends off the initial heading. No centroid
        # distance or assumed street centerline is supplied to the search.
        from shapely import union_all
        from shapely.geometry import box
        domain=union_all([box(-3,-3,15,3),box(9,-3,15,28)])
        paths,receipt=directed_paths(domain,(0.,0.),(3.,0.),0.)
        self.assertTrue(paths)
        self.assertLessEqual(receipt["directed_edge_checks"],4096)
        for points in paths:
            line=LineString(points)
            self.assertTrue(domain.covers(line))
            self.assertTrue(line.is_simple)
            self.assertGreaterEqual(line.length,20.)
            self.assertLessEqual(max(turn_angles(points)),.785399)
            self.assertEqual(points[:2],[(0.,0.),(3.,0.)])

    def test_guide_source_binding(self):
        mesh=decode(fixture_payload())
        manifest={"spawn":[0.,0.,1.,0.],"payload_sha256":"a"*64}
        route=plan(mesh,manifest["spawn"])["route"]
        raw=guide(mesh,manifest,route)
        self.assertEqual(raw["guide_kind"],"regional_diagnostic_path")
        self.assertEqual(raw["road_payload_sha256"],manifest["payload_sha256"])
        self.assertEqual(raw["origin_east_north_height"],list(mesh.origin))
        self.assertNotIn("street",raw)
        self.assertTrue(all(s["covered"] for s in raw["segments"]))
        self.assertFalse(raw["continuous_ride_verified"])
        invalid=dict(route,points_xz_m=[[0.,0.],[20.,10.]])
        with self.assertRaises(ValueError):guide(mesh,manifest,invalid)
