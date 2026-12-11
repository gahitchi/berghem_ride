# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.br01_native_motion import fixture_payload
from geo.br01_native_seams import choose
from geo.world_mesh import decode, Mesh


def evidence():
    return {"parts":[{"id":"a"},{"id":"b"}]}, {"seam_segments":[{
        "a":"a","b":"b","status":"exact_candidate","shared_length_m":10.,
        "a_ring":0,"a_segment":0,"b_ring":0,"b_segment":0,
        "local_xz":[[2.,-5.],[2.,5.]]
    }]}


class NativeSeamSelection(unittest.TestCase):
    def test_selects_crossing_with_both_wheels_before_target(self):
        manifest,seams=evidence()
        result,search=choose(decode(fixture_payload()),manifest,seams,1)
        self.assertEqual(len(result),1)
        self.assertLessEqual(search["tested"],4096)
        c=result[0]
        self.assertNotEqual(c["from_source_part_index"],c["to_source_part_index"])
        self.assertEqual(c["source_pair"],["a","b"])
        self.assertEqual(c["centerline_audit"]["interval_totals_m"]["gap"],0.)
        x,z,dx,dz=c["spawn"]
        self.assertGreater((2.-x)*dx,1.355)
        self.assertAlmostEqual(abs(z),0.)

    def test_rejects_discontinuous_source_evidence(self):
        manifest,seams=evidence()
        seams["seam_segments"][0]["status"]="discontinuous_candidate"
        result,search=choose(decode(fixture_payload()),manifest,seams)
        self.assertEqual(result,[])
        self.assertEqual(search["tested"],0)

    def test_rejects_gap_even_with_claimed_shared_boundary(self):
        mesh=decode(fixture_payload())
        vertices=tuple((x+(.1 if i>=4 else 0.),y,z,key)
                       for i,(x,y,z,key) in enumerate(mesh.vertices))
        mesh=Mesh(mesh.origin,vertices,mesh.triangles)
        manifest,seams=evidence()
        result,search=choose(mesh,manifest,seams)
        self.assertEqual(result,[])
        self.assertGreater(search["rejections"].get("corridor_coverage",0),0)
