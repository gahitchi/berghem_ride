# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import patch
try:
    from osgeo import ogr,osr
    import shapely
except ImportError:
    ogr=None

@unittest.skipIf(ogr is None,"optional geo compiler dependencies unavailable")
class RegionalInspectionLayerTests(unittest.TestCase):
    def test_missing_crs_does_not_abort_other_layers(self):
        from geo.dbgt_inspect import inspection_layer
        ds=ogr.GetDriverByName("Memory").CreateDataSource("inspection")
        ds.CreateLayer("MU_DIV",geom_type=ogr.wkbNone)
        crs=osr.SpatialReference()
        crs.ImportFromEPSG(7791)
        ds.CreateLayer("AC_VEI",srs=crs,geom_type=ogr.wkbPolygon25D)
        omissions={};stats={}
        self.assertIsNone(inspection_layer(ds,"MU_DIV","walls",omissions,stats))
        self.assertEqual(stats["MU_DIV"]["status"],"omitted")
        self.assertIn("CRS",omissions["walls"])
        self.assertIsNotNone(inspection_layer(ds,"AC_VEI","road",omissions,stats))
        self.assertEqual(stats["AC_VEI"]["authority_code"],"7791")
        self.assertIsNone(inspection_layer(ds,"MN_ARR","MN_ARR",omissions,stats))
        self.assertIn("unavailable",omissions["MN_ARR"])

    def test_incompatible_crs_rejected(self):
        from geo.dbgt_inspect import inspection_layer
        ds=ogr.GetDriverByName("Memory").CreateDataSource("wrong")
        crs=osr.SpatialReference()
        crs.ImportFromEPSG(4326)
        ds.CreateLayer("ALBERO",srs=crs,geom_type=ogr.wkbPoint)
        omissions={};stats={}
        self.assertIsNone(inspection_layer(ds,"ALBERO","ALBERO",omissions,stats))
        self.assertEqual(omissions["ALBERO"],"unexpected source CRS")
        self.assertEqual(stats["ALBERO"]["authority_code"],"4326")

    def test_exact_join_and_ambiguity(self):
        from geo.dbgt_inspect import unique_attribute_index,resolve_attributes
        rows=[{"CLASSID":"a","MU_DIV_QE":4.0},{"CLASSID":"b"},{"CLASSID":"b"},{"CLASSID":None}]
        index,ambiguous=unique_attribute_index(rows)
        self.assertEqual(ambiguous,{"b"})
        self.assertEqual(resolve_attributes("MU_DIV_MU_DIV_SUP",{"CLASSREF":"a"},index),rows[0])
        for ref in ("b"," a",None,"missing"):
            with self.assertRaises(ValueError):
                resolve_attributes("MU_DIV_MU_DIV_SUP",{"CLASSREF":ref},index)

    def test_documented_building_extrusions(self):
        from geo.dbgt_inspect import building_extrusion
        self.assertEqual(building_extrusion({"UN_VOL_EX":"01","UN_VOL_POR":"01","UN_VOL_QE":370.0}),(370.0,False))
        self.assertEqual(building_extrusion({"UN_VOL_EX":"02","UN_VOL_POR":"01","UN_VOL_QE":12.0}),(12.0,True))
        for attrs in ({"UN_VOL_EX":"02","UN_VOL_POR":"02","UN_VOL_QE":12.0},
                      {"UN_VOL_EX":"02","UN_VOL_POR":"01","UN_VOL_AV":12.0},
                      {"UN_VOL_EX":"02","UN_VOL_POR":"01","UN_VOL_QE":float("nan")}):
            with self.assertRaises(ValueError):
                building_extrusion(attrs)

    def test_registered_colle_aperto_zone(self):
        from geo.dbgt_inspect import load_zone
        zone,checksum=load_zone("colle-aperto-01")
        self.assertEqual(len(checksum),64)
        self.assertEqual(zone["bounds"],[551120,5061520,551340,5061740])
        self.assertFalse(zone["production_admitted"])
        self.assertFalse(any(zone["acceptance"]["gates"].values()))
        e0,n0,e1,n1=zone["bounds"]
        for landmark in zone["landmarks"]:
            if "locator_projected_east_north" in landmark:
                e,n=landmark["locator_projected_east_north"]
                self.assertTrue(e0<=e<=e1 and n0<=n<=n1)
        with self.assertRaises(ValueError):
            load_zone("../unknown")
