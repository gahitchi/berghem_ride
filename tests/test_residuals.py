# SPDX-License-Identifier: GPL-3.0-only
import unittest
import numpy as np
from osgeo import ogr
from geo.cross_reference import srs
from geo.residuals import classify,local_sample,summarize,inspect,anchor_xy,surface_group

class ResidualTests(unittest.TestCase):
    def setUp(self):
        self.grid=np.array([[10.,12.],[14.,16.]])
        self.gt=(100,1,0,200,0,-1)
    def record(self,z=13,q=13,x=101,y=199,cat="01",fid=1):
        return dict(fid=fid,xyz=(x,y,z),height_attribute=q,categories={"PT_QUO_SED":cat})
    def test_derivative(self):
        h,g=local_sample(self.grid,self.gt,101,199)
        self.assertEqual(h,13)
        self.assertAlmostEqual(g,20**.5)
    def test_missing(self):
        self.grid[1,1]=np.nan
        self.assertIsNone(local_sample(self.grid,self.gt,101,199))
    def test_category_accounting(self):
        r=classify([self.record(),self.record(z=33,q=32,cat="02",fid=2)],self.grid,self.gt,(101,199))
        self.assertEqual(r["overall"]["count"],2)
        self.assertEqual(r["overall"]["above"]["10.0"],1)
        self.assertEqual(r["source_category_groups"]["PT_QUO_SED"]["02"]["median_signed"],20)
        self.assertEqual(r["height_attribute_vs_geometry_z"]["above_one_millimetre"],1)
        self.assertEqual(r["diagnostic_window"]["inside"]["count"],2)
        self.assertFalse(r["world_compiler_admitted"])
    def test_region(self):
        r=classify([self.record()],self.grid,self.gt,(2000,3000))
        self.assertEqual(r["diagnostic_window"]["outside"]["count"],1)
    def test_threshold_strict(self):
        self.assertEqual(summarize([10,10.001,-11])["above"]["10.0"],2)
    def test_point_budget(self):
        with self.assertRaises(ValueError):classify([self.record()],self.grid,self.gt,(101,199),max_points=0)
    def test_empty(self):
        with self.assertRaises(ValueError):classify([],self.grid,self.gt,(101,199))
    def test_inspect_attributes(self):
        ds=ogr.GetDriverByName("Memory").CreateDataSource("fixture")
        l=ds.CreateLayer("PT_QUO",srs(7791),ogr.wkbPoint25D)
        l.CreateField(ogr.FieldDefn("PT_QUO_SED",ogr.OFTString))
        l.CreateField(ogr.FieldDefn("PT_QUO_Q",ogr.OFTReal))
        f=ogr.Feature(l.GetLayerDefn())
        f.SetField("PT_QUO_SED","01");f.SetField("PT_QUO_Q",13.)
        f.SetGeometry(ogr.CreateGeometryFromWkt("POINT Z (101 199 13)"))
        self.assertEqual(l.CreateFeature(f),0)
        r=inspect(ds,self.grid,self.gt)
        self.assertEqual(r["available_category_fields"],["PT_QUO_SED"])
        self.assertTrue(r["height_attribute_available"])
        self.assertEqual(r["height_attribute_vs_geometry_z"]["count"],1)
    def test_anchor(self):
        x,y=anchor_xy()
        self.assertTrue(548000<x<556000 and 5055000<y<5065000)
    def test_surface_semantics(self):
        for code in ("01","0101","0102","0103","0104"):
            self.assertEqual(surface_group(code),"ground")
        self.assertEqual(surface_group("0302"),"roof_or_eaves")
        self.assertEqual(surface_group("0301"),"structure_foot")
        self.assertEqual(surface_group("95"),"other_or_unknown")
        self.assertEqual(surface_group("0109"),"other_or_unknown")
    def test_ground_roof_separate(self):
        r=classify([self.record(cat="0101"),self.record(z=33,cat="0302",fid=2)],self.grid,self.gt,(101,199))
        self.assertEqual(r["surface_semantics"]["ground"]["median_absolute"],0)
        self.assertEqual(r["surface_semantics"]["roof_or_eaves"]["median_absolute"],20)
        self.assertEqual(r["overall"]["count"],2)
    def test_district_semantic_accounting(self):
        polygon=ogr.CreateGeometryFromWkt("POLYGON ((100.5 198.5,101.2 198.5,101.2 200,100.5 200,100.5 198.5))")
        r=classify([self.record(cat="0101"),self.record(x=101.3,cat="0302",fid=2)],self.grid,self.gt,(101,199),district=polygon)
        self.assertEqual(r["official_district"]["inside"]["count"],1)
        self.assertEqual(r["official_district"]["outside"]["count"],1)
        self.assertIn("ground",r["official_district"]["inside_surface_semantics"])
        self.assertFalse(r["official_district"]["game_scope_approved"])
