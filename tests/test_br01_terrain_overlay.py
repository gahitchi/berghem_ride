# SPDX-License-Identifier: GPL-3.0-only
import unittest
from shapely.geometry import box
from shapely import union_all
from geo.br01_terrain_overlay import select_tiles, clipped_tile, MAX_SLIVER_AREA
from geo.world_mesh import Mesh, decode
from geo.terrain_mesh import GRID,TILE


class TerrainCorridorSelection(unittest.TestCase):
    def setUp(self):
        self.origin=(GRID[0]+.5,GRID[3]-.5,0.)

    def test_selects_whole_tiles_not_enclosing_rectangle(self):
        road=union_all([box(20,20,40,360),box(20,340,360,360)])
        tiles,scanned=select_tiles(road,self.origin,25.)
        self.assertIn((0,0),tiles)
        self.assertIn((0,2),tiles)
        self.assertIn((2,2),tiles)
        self.assertNotIn((2,0),tiles)
        self.assertLess(len(tiles),scanned)

    def test_tile_boundary_included(self):
        road=box(TILE+25,20,TILE+40,40)
        tiles,_=select_tiles(road,self.origin,25.)
        self.assertIn((0,0),tiles)
        self.assertIn((1,0),tiles)
        self.assertEqual(len(set(tiles)),len(tiles))

    def test_rejects_outside_grid(self):
        with self.assertRaises(ValueError):
            select_tiles(box(-1000,-1000,-900,-900),self.origin,25.)

    def test_float32_clip_sliver_is_explicitly_accounted(self):
        # The source triangle is representable, but the uncovered strip
        # at local X=500 is narrower than one float32 coordinate ULP.
        mesh=Mesh((500.,0.,0.),((0.,10.,0.,0),(0.,10.,1.,1),(1.,10.,0.,2)),
                  ((0,1,2,0,9),))
        raw,counts=clipped_tile(mesh,(0.,0.,0.),box(500.+1e-7,-1.,502.,2.))
        self.assertIsNone(raw)
        self.assertGreater(len(counts["quantization_omissions"]),0)
        self.assertGreater(counts["quantization_omitted_area_nominal"],0.)
        self.assertLess(counts["quantization_omitted_area_nominal"],MAX_SLIVER_AREA)
        self.assertTrue(all(r["source_cell"]==9 for r in counts["quantization_omissions"]))

    def test_representable_clipped_terrain_retains_upward_surface(self):
        mesh=Mesh((500.,0.,0.),((0.,10.,0.,0),(0.,11.,1.,1),(1.,12.,0.,2)),
                  ((0,1,2,0,9),))
        raw,counts=clipped_tile(mesh,(0.,0.,0.),box(500.5,-1.,502.,2.))
        self.assertIsNotNone(raw)
        self.assertEqual(counts["quantization_omissions"],[])
        q=decode(raw)
        for x,y,z,_ in q.vertices:
            self.assertAlmostEqual(y,10.+2.*(x-500.)+z,places=5)

    def test_bounded_visual_terrain_preserves_source_plane(self):
        from shapely.geometry import Polygon
        mesh=Mesh((0.,0.,0.),((0.,10.,0.,0),(0.,12.,2.,1),(2.,14.,0.,2)),
                  ((0,1,2,0,9),))
        keep=box(.25,.25,1.25,1.25)
        mask=box(.5,.4,.75,.6)
        raw,counts=clipped_tile(mesh,mesh.origin,mask,keep)
        q=decode(raw)
        shapes=[Polygon([(q.vertices[i][0],q.vertices[i][2]) for i in t[:3]]) for t in q.triangles]
        expected=Polygon([(0,0),(0,2),(2,0)]).intersection(keep).difference(mask)
        self.assertAlmostEqual(union_all(shapes).symmetric_difference(expected).area,0.,places=6)
        self.assertEqual(counts["clipped"],1)
        self.assertTrue(all(t[4]==9 for t in q.triangles))
        for x,y,z,_ in q.vertices:
            self.assertAlmostEqual(y,10.+2.*x+z,places=5)
        raw,counts=clipped_tile(mesh,mesh.origin,mask,box(3,3,4,4))
        self.assertIsNone(raw)
        self.assertEqual(counts["removed"],1)

    def test_polygonal_coverage_and_real_gap_rejection(self):
        from shapely.geometry import GeometryCollection,LineString,Polygon
        from geo.br01_terrain_overlay import polygon_pieces,triangulation_coverage
        a=Polygon([(0,0),(0,1),(1,0)])
        remainder=GeometryCollection([a,LineString([(2,0),(3,0)])])
        self.assertEqual(triangulation_coverage(list(polygon_pieces(remainder)),[a]),0.)
        with self.assertRaises(ValueError):
            triangulation_coverage([a],[Polygon([(0,0),(0,.5),(.5,0)])])
        with self.assertRaises(ValueError):
            triangulation_coverage([a],[a,a])

    def test_building_mask_excludes_elevated_shells_and_binds_payload(self):
        import json
        import tempfile
        from pathlib import Path
        from geo.world_mesh import encode,sha256,publish
        from geo.world_collection import DBGT
        from geo.br01_terrain_overlay import building_mask
        from shapely.geometry import Point
        # Two identical source extrusion profiles, one translated four
        # metres and with an explicit elevated downward-facing underside.
        ground=((0.,2.,0.,0),(0.,2.,1.,1),(1.,2.,0.,2),(0.,0.,0.,3),(1.,0.,0.,4))
        high=((4.,2.,0.,5),(4.,2.,1.,6),(5.,2.,0.,7),(4.,1.,0.,8),(5.,1.,0.,9),(4.,1.,1.,10))
        faces=((0,1,2,0,0),(3,4,2,0,0),(3,2,0,0,0),(5,6,7,0,1),(8,9,7,0,1),(8,7,5,0,1),(8,9,10,0,1))
        q=Mesh((0.,0.,0.),ground+high,faces,2)
        data=encode(q)
        row={"id":"buildings-000","payload_bytes":len(data),"payload_sha256":sha256(data),
             "vertex_count":11,"triangle_count":7,"features":[
             {"vertex_start":0,"vertex_count":5,"triangle_start":0,"triangle_count":3,"source_type":"01","extrusion_type":"02"},
             {"vertex_start":5,"vertex_count":6,"triangle_start":3,"triangle_count":4,"source_type":"04","extrusion_type":"02","underpass_intrados_visual_only":True}]}
        with tempfile.TemporaryDirectory() as tmp:
            road=Path(tmp);root=road/"buildings"
            publish(root/row["id"],data,row)
            manifest={"kind":"br01_volumetric_building_overlay","source_layer":"UN_VOL","source_member_sha256":DBGT,
                      "road_payload_sha256":"a"*64,"origin_east_north_height":list(q.origin),"visual_only":True,
                      "collision_enabled":False,"production_admitted":False,"surface_model":"source_extrusion_envelope",
                      "parts":[row],"payload_bytes":len(data)}
            path=root/"buildings.json"
            path.write_text(json.dumps(manifest))
            shape,digest,ng,ne=building_mask(road,"a"*64,q.origin)
            self.assertEqual((ng,ne),(1,1))
            self.assertEqual(digest,sha256(path.read_bytes()))
            self.assertTrue(shape.covers(Point(.1,.1)))
            self.assertFalse(shape.covers(Point(4.1,.1)))
            self.assertAlmostEqual(shape.area,.5)
            manifest["parts"][0]["payload_sha256"]="b"*64
            path.write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):building_mask(road,"a"*64,q.origin)
