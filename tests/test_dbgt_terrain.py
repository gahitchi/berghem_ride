# SPDX-License-Identifier: GPL-3.0-only
import unittest
try:
    import numpy as np
    from osgeo import gdal
    import shapely
except ImportError:
    np=None

@unittest.skipIf(np is None,"optional geo dependencies unavailable")
class RegionalTerrainTest(unittest.TestCase):
    def test_exact_overlap(self):
        from geo.dbgt_terrain import merge_window
        grid=np.full((3,4),np.nan)
        seen=np.zeros(grid.shape,bool)
        a=np.array([[1.,2.],[3.,4.]])
        merge_window(grid,seen,a,np.ones((2,2),bool),0,0)
        merge_window(grid,seen,a[:,1:],np.ones((2,1),bool),1,0)
        with self.assertRaises(ValueError):
            merge_window(grid,seen,np.array([[99.]]),np.ones((1,1),bool),1,0)
        with self.assertRaises(ValueError):
            merge_window(grid,seen,np.array([[2.]]),np.zeros((1,1),bool),1,0)
    def test_tiling_and_nodata(self):
        from geo.dbgt_terrain import compile_tiles,hillshade
        from geo.terrain_mesh import GRID
        import base64
        a=np.full((3,130),310.25)
        a[0,0]=np.nan
        origin=(GRID[0]+100,GRID[3]-100,0.)
        meshes,rows=compile_tiles(a,1,1,origin)
        self.assertEqual(len(meshes),2)
        self.assertEqual(sum(r["triangles"] for r in rows),2*(2*129-1))
        self.assertTrue(all(v[1]==310.25 for _,q in meshes for v in q.vertices))
        left={tuple(v[:3]) for v in meshes[0][1].vertices}
        right={tuple(v[:3]) for v in meshes[1][1].vertices}
        self.assertEqual(len(left&right),3)
        shade=hillshade(a,1,1,origin)
        image=np.frombuffer(base64.b64decode(shade["rgba_base64"]),dtype=np.uint8).reshape(3,130,4)
        self.assertEqual(image[0,0,3],0)
        self.assertEqual(image[1,1,3],255)
    def test_height_residual_no_fit(self):
        from geo.dbgt_terrain import height_disagreement
        from geo.world_mesh import Mesh
        from geo.terrain_mesh import GRID
        origin=(GRID[0]+.5,GRID[3]-.5,0.)
        q=Mesh(origin,((.25,12.,.25,0),(.25,12.,.75,1),(.75,12.,.25,2)),((0,1,2,0,0),))
        r=height_disagreement(np.full((3,3),10.),0,0,{"road":[("r",q)]},origin)
        self.assertEqual(r["road"]["source_minus_dtm"]["median_signed"],2.)
        self.assertEqual(r["road"]["source_minus_dtm"]["count"],3)
