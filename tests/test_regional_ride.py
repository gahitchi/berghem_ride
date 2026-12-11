# SPDX-License-Identifier: GPL-3.0-only
import unittest
try:
    import shapely
    from osgeo import ogr
except ImportError:
    shapely=None

@unittest.skipIf(shapely is None,"optional geo dependencies unavailable")
class RegionalRideTests(unittest.TestCase):
    def test_conflicts_and_seams(self):
        from geo.regional_ride import component_candidates
        parts=[{"name":n,"manifest":{"source_area_m2":10.}} for n in "abcde"]
        seams={"positive_area_overlaps":[{"a":"d","b":"e"}],
               "candidate_adjacency":[{"a":"a","b":"b","length_by_status_m":{"exact_candidate":2.}},
                 {"a":"b","b":"c","length_by_status_m":{"discontinuous_candidate":4.}},
                 {"a":"c","b":"d","length_by_status_m":{"exact_candidate":3.}}]}
        candidates,conflict=component_candidates(parts,seams)
        self.assertEqual(candidates[0],["a","b"])
        self.assertEqual(conflict,["d","e"])
        self.assertNotIn(["a","b","c"],candidates)
    def test_supported_spawn_and_grade_rejection(self):
        from geo.regional_ride import find_spawn
        from geo.world_mesh import Mesh
        from shapely.geometry import Polygon
        import shapely
        # Flat 30 x 12 m road, then the same surface with no acceptable
        # heading along its long axis and insufficient space sideways.
        def fixture(width,slope):
            vertices=((0.,0.,0.,0),(30.,30*slope,0.,1),(0.,0.,width,2),(30.,30*slope,width,3))
            q=Mesh((0.,0.,0.),vertices,((0,2,1,0,0),(1,2,3,0,0)))
            f=[Polygon([(vertices[i][0],vertices[i][2]) for i in t[:3]]) for t in q.triangles]
            return q,shapely.union_all(f),f
        spawn,evidence=find_spawn(*fixture(12.,0.))
        self.assertAlmostEqual(evidence["longitudinal_grade"],0.)
        self.assertAlmostEqual(spawn[2]**2+spawn[3]**2,1.)
        with self.assertRaises(ValueError):
            find_spawn(*fixture(1.,.5))

    def test_registered_core_spawn(self):
        from geo.regional_ride import find_spawn
        from geo.world_mesh import Mesh
        from shapely.geometry import Polygon,box,LineString
        vertices=((0.,0.,0.,0),(100.,0.,0.,1),(0.,0.,20.,2),(100.,0.,20.,3))
        q=Mesh((0.,0.,0.),vertices,((0,2,1,0,0),(1,2,3,0,0)))
        f=[Polygon([(vertices[i][0],vertices[i][2]) for i in t[:3]]) for t in q.triangles]
        surface=shapely.union_all(f)
        core=box(78.,2.,98.,18.)
        spawn,evidence=find_spawn(q,surface,f,core)
        x,z,dx,dz=spawn
        self.assertTrue(core.covers(LineString([(x-2*dx,z-2*dz),(x+8*dx,z+8*dz)]).buffer(.35)))
        self.assertTrue(evidence["registered_core_corridor_checked"])
        self.assertEqual(len(q.triangles),2)
        with self.assertRaises(ValueError):
            find_spawn(q,surface,f,box(78.,2.,80.,4.))
        with self.assertRaises(ValueError):
            find_spawn(q,surface,f,box(110.,2.,130.,18.))
