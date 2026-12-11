# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import tempfile
import unittest
from geo.world_mesh import Mesh,decode
from geo.regional_spatial import pack,select

class SpatialPackageTests(unittest.TestCase):
    def test_cross_boundary_part_once(self):
        o=(550000.,5060000.,0.)
        q=Mesh(o,((120.,300.,0.,0),(120.,300.,20.,1),(140.,300.,0.,2)),((0,1,2,0,0),))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"stream"
            r=pack(root,{"road":[("AC_VEI-1-0",q)]},o,"0"*64)
            m=json.loads((root/"manifest.json").read_text())
            self.assertEqual(r["source_parts"],1)
            self.assertEqual(r["batches"],1)
            self.assertEqual(m["cells"]["0,0"],m["cells"]["1,0"])
            self.assertEqual(select(m,(140.,0.),1.),["batch-0000"])
            self.assertEqual(select(m,(400.,0.),1.),[])
            batch=decode((root/"batch-0000.brmesh").read_bytes())
            self.assertEqual(batch.vertices,q.vertices)
            self.assertEqual(batch.triangles,q.triangles)
