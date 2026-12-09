# SPDX-License-Identifier: GPL-3.0-only
import unittest
import numpy as np
from osgeo import ogr
from geo.cross_reference import sample,stats,spot_layer,evaluate,inspect_points,srs

class Identity:
    def TransformPoint(self,x,y):
        return x,y,0

class CrossTests(unittest.TestCase):
    def setUp(self):
        self.grid=np.array([[10.,12.],[14.,16.]])
        self.gt=(100,1,0,200,0,-1)
    def test_pixel_center(self):
        self.assertEqual(sample(self.grid,self.gt,100.5,199.5),10)
    def test_interpolation(self):
        self.assertEqual(sample(self.grid,self.gt,101,199),13)
    def test_nodata(self):
        self.grid[1,1]=np.nan
        self.assertIsNone(sample(self.grid,self.gt,101,199))
    def test_outside(self):
        self.assertIsNone(sample(self.grid,self.gt,99,199))
    def test_stats(self):
        self.assertEqual(stats([-1,1])["rmse"],1)
        self.assertEqual(stats([])["matched"],0)
    def test_evaluate(self):
        r=evaluate([(101,199,15),(99,199,0)],self.grid,self.gt,{7791:Identity(),32632:None})
        self.assertEqual(r[0]["median_signed"],2)
        self.assertEqual(r[0]["no_valid_sample_or_transform"],1)
        self.assertFalse(r[1]["operation_available"])
    def test_layer_identity(self):
        for name in ("PT_QUO","P050102","Punto quotato"):
            self.assertTrue(spot_layer(name))
        self.assertFalse(spot_layer("building"))
    def test_spot_z(self):
        ds=ogr.GetDriverByName("Memory").CreateDataSource("fixture")
        l=ds.CreateLayer("PT_QUO",srs(7791),ogr.wkbPoint25D)
        f=ogr.Feature(l.GetLayerDefn());f.SetGeometry(ogr.CreateGeometryFromWkt("POINT Z (550000 5060000 250)"))
        self.assertEqual(l.CreateFeature(f),0)
        points,layers=inspect_points(ds)
        self.assertEqual(points,[(550000.,5060000.,250.)])
        self.assertEqual(layers[0]["usable"],1)
        l.ResetReading()
        with self.assertRaises(ValueError):inspect_points(ds,max_points=0)
