# SPDX-License-Identifier: GPL-3.0-only
import unittest
try:
    import shapely
except ImportError:
    shapely=None

@unittest.skipIf(shapely is None,"optional geo dependencies unavailable")
class FacadeTests(unittest.TestCase):
    def test_exact_vertical_faces_and_conflicts(self):
        from geo.br01_facades import extract_faces,conflict_indices
        from geo.world_mesh import Mesh
        from shapely.geometry import box
        q=Mesh((0.,0.,0.),((0.,2.,0.,0),(0.,2.,1.,1),(1.,2.,0.,2),
            (0.,0.,0.,3),(1.,0.,0.,4)),((0,1,2,0,0),(3,4,2,0,0),(3,2,0,0,0)),2)
        row={"vertex_start":0,"vertex_count":5,"triangle_start":0,"triangle_count":3,
             "source_type":"01","extrusion_type":"02"}
        shape,faces=extract_faces(q,row,0)
        self.assertEqual(len(faces),2)
        self.assertEqual(shape.area,.5)
        self.assertEqual(conflict_indices([shape],box(1,0,2,1)),{})
        self.assertIn(0,conflict_indices([shape],box(0,0,.2,.2)))
        self.assertEqual(set(conflict_indices([shape,shape],box(2,2,3,3))),{0,1})

    def test_elevated_shell_requires_explicit_visual_only_class(self):
        from geo.br01_facades import extract_faces
        from geo.world_mesh import Mesh
        q=Mesh((0.,0.,0.),((0.,2.,0.,0),(0.,2.,1.,1),(1.,2.,0.,2),
            (0.,1.,0.,3),(1.,1.,0.,4),(0.,1.,1.,5)),
            ((0,1,2,0,0),(3,4,2,0,0),(3,2,0,0,0),(3,4,5,0,0)),2)
        row={"vertex_start":0,"vertex_count":6,"triangle_start":0,"triangle_count":4,
             "source_type":"04","extrusion_type":"02","underpass_intrados_visual_only":True}
        shape,faces=extract_faces(q,row,0)
        self.assertEqual(shape.area,.5)
        self.assertEqual(len(faces),2)
        row["underpass_intrados_visual_only"]=False
        with self.assertRaises(ValueError):
            extract_faces(q,row,0)
