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
