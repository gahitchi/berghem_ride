# SPDX-License-Identifier: GPL-3.0-only
import json
import struct
import tempfile
import unittest
from pathlib import Path
from geo.world_mesh import Mesh,encode,sha256,publish
from geo.world_collection import DBGT
from geo.br01_inspect import export

class MapInspection(unittest.TestCase):
    def test_exact_glb_geometry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            q=Mesh((100.,200.,0.),((0.,2.,0.,0),(0.,3.,1.,1),(1.,4.,0.,2)),((0,1,2,0,0),))
            data=encode(q)
            publish(root/"ride",data,{"kind":"br01_experimental_road_riding","source_member_sha256":DBGT,
                    "production_admitted":False,"terrain_road_fusion":False,"origin_east_north_height":list(q.origin),
                    "payload_bytes":len(data),"payload_sha256":sha256(data),"vertex_count":3,"triangle_count":1})
            r=export(root/"ride",root/"inspection")
            self.assertEqual(r["layers"]["road"]["triangles"],1)
            raw=(root/"inspection/map.glb").read_bytes()
            self.assertEqual(struct.unpack_from("<4sII",raw),(b"glTF",2,len(raw)))
            n,kind=struct.unpack_from("<I4s",raw,12)
            self.assertEqual(kind,b"JSON")
            model=json.loads(raw[20:20+n])
            off=20+n+8
            view=model["bufferViews"][0]
            self.assertEqual(struct.unpack_from("<9f",raw,off+view["byteOffset"]),tuple(x for v in q.vertices for x in v[:3]))
            self.assertIn("terrain",r["omissions"])
            self.assertIn("map inspection",(root/"inspection/map.html").read_text())
            with self.assertRaises(ValueError):export(root/"ride",root/"inspection")
