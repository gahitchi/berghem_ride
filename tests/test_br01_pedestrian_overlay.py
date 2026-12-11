# SPDX-License-Identifier: GPL-3.0-only
import unittest
from shapely.geometry import box
from geo.br01_pedestrian_overlay import conflicts,footprint
from geo.world_mesh import Mesh

class PedestrianTest(unittest.TestCase):
    def test_overlap_rejects_all_participants(self):
        road=box(0,0,10,2)
        shapes=[box(0,2,2,3),box(1,2.5,3,4),box(4,1,6,3),box(7,2,8,3)]
        bad=conflicts(shapes,road)
        self.assertEqual(set(bad),{0,1,2})
        self.assertEqual(bad[0][0]["other"],1)
        self.assertEqual(bad[2][0]["other"],"road")
        self.assertAlmostEqual(bad[2][0]["area_m2"],2.)
    def test_footprint_local_xz(self):
        q=Mesh((100.,200.,0.),((0.,2.,0.,0),(0.,3.,1.,1),(1.,4.,0.,2)),((0,1,2,0,0),))
        self.assertAlmostEqual(footprint(q).area,.5)
    def test_touch_is_not_overlap(self):
        self.assertEqual(conflicts([box(0,1,1,2),box(1,1,2,2)],box(0,0,2,1)),{})

    def test_small_road_clip_preserves_plane_and_nonoverlap(self):
        from geo.br01_pedestrian_overlay import clip_small_road_conflict
        from geo.world_mesh import encode,decode,sha256
        # A 0.5 mm strip crosses a surveyed road boundary. The original
        # plane is y = 2 + 0.1*x + 0.2*z.
        verts=((0.,2.,0.,0),(0.,2.8,4.,1),(4.,3.2,4.,2),(4.,2.4,0.,3))
        q=decode(encode(Mesh((100.,200.,0.),verts,((0,1,2,0,0),(0,2,3,0,0)))))
        road=box(-1,-1,.0005,5)
        staged=[(0,q,sha256(encode(q)))]
        overlap=conflicts([footprint(q)],road)[0]
        parts,r=clip_small_road_conflict(staged,road,overlap)
        out=parts[0][1]
        self.assertEqual(len(parts),1)
        self.assertEqual(out.origin,q.origin)
        self.assertEqual(footprint(out).intersection(road).area,0.)
        self.assertLess(r["lost_area_m2"],.02)
        self.assertTrue(r["source_plane_preserved"])
        self.assertFalse(r["seam_continuity_verified"])
        self.assertEqual(r["parts"][0]["clipped_payload_sha256"],sha256(encode(out)))
        for x,y,z,_ in out.vertices:
            self.assertAlmostEqual(y,2+.1*x+.2*z,places=5)
        with self.assertRaises(ValueError):
            clip_small_road_conflict(staged,road,overlap+[{"other":1,"area_m2":.001}])
        large=box(-1,-1,.02,5)
        with self.assertRaises(ValueError):
            clip_small_road_conflict(staged,large,conflicts([footprint(q)],large)[0])

    def test_clipped_geometry_remains_visual_only(self):
        from geo.br01_environment import select_support
        q=Mesh((0.,0.,0.),((0.,0.,0.,0),(0.,0.,1.,1),(1.,0.,0.,2)),((0,1,2,0,0),),2)
        row={"vertex_start":0,"vertex_count":3,"triangle_start":0,"triangle_count":1,
             "feature_id":12,"source_part":0,"bounded_road_clip":True}
        v,t,s,r=select_support(q,[row])
        self.assertEqual((v,t,s),([],[],[]))
        self.assertEqual(r[0]["reason"],"bounded_road_clip_visual_only_pending_seam_qualification")
