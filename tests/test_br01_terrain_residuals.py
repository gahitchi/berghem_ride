# SPDX-License-Identifier: GPL-3.0-only
import unittest
import numpy as np
from geo.br01_terrain_residuals import surface_heights,sample,compare,GRID,distributed_indices

class Identity:
    def TransformPoint(self,x,y):
        return x,y,0

class Band:
    def __init__(self,a):
        self.a=a
    def ReadAsArray(self,x,y,w,h):
        return self.a[y:y+h,x:x+w]

class Raster:
    def __init__(self,a):
        self.a=a
        self.RasterYSize,self.RasterXSize=a.shape
    def GetRasterBand(self,i):
        return Band(self.a)

class LocalResidualTests(unittest.TestCase):
    def test_nonplanar_diagonal(self):
        a=np.array([[0.,0.],[0.,4.]])
        self.assertEqual(surface_heights(a,.25,.25),(0.,.25))
        self.assertEqual(surface_heights(a,.75,.75),(2.,2.25))
        self.assertEqual(surface_heights(a,.5,.5),(0.,1.))
    def test_planar(self):
        self.assertEqual(surface_heights(np.array([[10.,12.],[14.,16.]]),.5,.5),(13.,13.))
    def test_hole_and_outside(self):
        self.assertIsNone(surface_heights(np.array([[0.,0.],[0.,np.nan]]),.1,.1))
        self.assertIsNone(sample((np.zeros((2,2)),0,0),GRID[0]-1,GRID[3]))
    def test_compare_accounting(self):
        raster=Raster(np.array([[10.,12.,14.],[14.,16.,18.],[18.,20.,22.]]))
        x,y=GRID[0]+1,GRID[3]-1
        samples=[("survey_boundary",(x,y,15.)),("canonical_road_interior",(x,y,12.)),
                 ("survey_boundary",(x-100,y,0.))]
        r=compare(raster,samples,{7791:Identity(),32632:None})
        g=r[0]["groups"]
        self.assertEqual(g["survey_boundary"]["requested"],2)
        self.assertEqual(g["survey_boundary"]["nodata_or_outside"],1)
        self.assertEqual(g["survey_boundary"]["road_minus_canonical_terrain"]["median_signed"],2.)
        self.assertEqual(g["canonical_road_interior"]["road_minus_canonical_terrain"]["median_signed"],-1.)
        self.assertFalse(r[1]["operation_available"])

    def test_sparse_spatial_blocks(self):
        raster=Raster(np.full((1100,1100),10.,dtype=np.float64))
        samples=[("survey_boundary",(GRID[0]+1,GRID[3]-1,12.)),
                 ("survey_boundary",(GRID[0]+1098,GRID[3]-1098,14.))]
        r=compare(raster,samples,{7791:Identity()})[0]
        self.assertEqual(r["read_blocks"],2)
        g=r["groups"]["survey_boundary"]
        self.assertEqual(g["road_minus_canonical_terrain"]["count"],2)
        self.assertEqual(g["road_minus_canonical_terrain"]["median_signed"],3.)
    def test_deterministic_sample_budget(self):
        self.assertEqual(distributed_indices(10,4),[0,2,5,7])
        self.assertEqual(distributed_indices(3,10),[0,1,2])
        self.assertEqual(distributed_indices(0,10),[])
        with self.assertRaises(ValueError):distributed_indices(3,-1)
