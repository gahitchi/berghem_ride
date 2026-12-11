# SPDX-License-Identifier: GPL-3.0-only
import unittest
from shapely.geometry import box
from shapely import union_all
from geo.br01_terrain_overlay import select_tiles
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
