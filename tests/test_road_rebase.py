# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.world_mesh import Mesh,encode,decode
from geo.world_collection import rebase,road_source_vertices
class RoadRebaseTests(unittest.TestCase):
    def part(self,origin,points):
        e,n,h=origin
        verts=tuple((x-e,z-h,n-y,i) for i,(x,y,z) in enumerate(points))
        mesh=decode(encode(Mesh(origin,verts,((0,1,2,0,0),))))
        manifest={"source_vertex_table":[{"source_key":i,"source_xyz":list(p)} for i,p in enumerate(points)]}
        return mesh,manifest
    def test_shared_source_vertices(self):
        a=(551000.123456,5061000.345678,220.123456)
        b=(551100.987654,5061000.345678,221.234567)
        c=(551000.123456,5061100.123456,222.345678)
        d=(551100.987654,5060900.123456,219.987654)
        m1,r1=self.part((a[0],a[1],0),(a,b,c))
        m2,r2=self.part((d[0],d[1],0),(b,a,d))
        origin=(551000.,5061000.,0.)
        _,q1,_=rebase(m1,origin,r1)
        _,q2,_=rebase(m2,origin,r2)
        self.assertEqual(q1.vertices[0][:3],q2.vertices[1][:3])
        self.assertEqual(q1.vertices[1][:3],q2.vertices[0][:3])
    def test_forged_source_table_rejected(self):
        a=(551000.,5061000.,220.)
        m,r=self.part((a[0],a[1],0),(a,(551001.,5061000.,220.),(551000.,5061001.,220.)))
        r["source_vertex_table"][0]["source_xyz"][2]+=1
        with self.assertRaises(ValueError):road_source_vertices(m,r)
