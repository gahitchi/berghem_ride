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

    def test_surveyed_underpass_intrados(self):
        from geo.dbgt_inspect import compile_feature
        g=ogr.CreateGeometryFromWkt("POLYGON Z ((551200 5061640 372,551204 5061640 373,551204 5061644 373,551200 5061644 372,551200 5061640 372))")
        origin=(551200.,5061640.,0.)
        attrs={"UN_VOL_EX":"02","UN_VOL_POR":"04","UN_VOL_QE":6.0}
        with self.assertRaises(ValueError):compile_feature("UN_VOL",attrs,g,origin)
        q,=compile_feature("UN_VOL",attrs,g,origin,allow_underpass=True)
        self.assertEqual(min(v[1] for v in q.vertices),372.)
        self.assertEqual(max(v[1] for v in q.vertices),379.)
        underside=[]
        for t in q.triangles:
            a,b,c=(q.vertices[i] for i in t[:3])
            ny=(b[2]-a[2])*(c[0]-a[0])-(b[0]-a[0])*(c[2]-a[2])
            if ny<0:underside.append((a,b,c))
        self.assertEqual(len(underside),2)
        for t in underside:
            for x,y,z,_ in t:self.assertAlmostEqual(y,372.+x/4.)
        with self.assertRaises(ValueError):
            compile_feature("UN_VOL",dict(attrs,UN_VOL_POR="03"),g,origin,allow_underpass=True)

    def test_zone_evidence_retains_rejected_candidates(self):
        from geo.dbgt_inspect import load_zone
        from geo.zone_landmarks import Inventory
        from shapely.geometry import box
        zone,_=load_zone("colle-aperto-01")
        inventory=Inventory(zone,(551230.,5061630.,0.))
        e,n=inventory.locators["porta-sant-alessandro"][0]["east_north"]
        g=ogr.CreateGeometryFromWkt("POLYGON Z ((0 0 372,4 0 372,4 4 372,0 4 372,0 0 372))")
        row=inventory.add("UN_VOL",123,box(e-2,n-2,e+2,n+2),g,{"UN_VOL_POR":"04"},[])
        row["status"]="outline_only"
        report=inventory.report()
        self.assertEqual(report["landmarks"][0]["candidates"][0]["fid"],123)
        self.assertEqual(report["landmarks"][0]["candidates"][0]["distances_m"][0],0.)
        self.assertFalse(report["identity_confirmed"])
        self.assertEqual(report["features"][0]["source_z_range"],[372.,372.])

    def test_all_zone_features_and_layer_rankings(self):
        from geo.dbgt_inspect import load_zone
        from geo.zone_landmarks import Inventory
        from shapely.geometry import box
        zone,_=load_zone("colle-aperto-01")
        inventory=Inventory(zone,(551230.,5061630.,0.))
        self.assertEqual(len(inventory.locators["porta-sant-alessandro"]),3)
        self.assertEqual(len(inventory.locators["la-marianna"]),2)
        e,n=inventory.locators["porta-sant-alessandro"][0]["east_north"]
        g=ogr.CreateGeometryFromWkt("POLYGON Z ((0 0 372,4 0 372,4 4 372,0 4 372,0 0 372))")
        for i in range(12):
            inventory.add("AC_VEI",i,box(e-1,n-1,e+1,n+1),g,{},[])
        inventory.add("UN_VOL",123,box(e+5,n+5,e+8,n+8),g,{"UN_VOL_POR":"04"},[])
        inventory.add("UN_VOL",124,box(e+1000,n+1000,e+1001,n+1001),g,{},[])
        report=inventory.report()
        self.assertEqual(len(report["features"]),14)
        gate=report["landmarks"][0]
        self.assertEqual(gate["candidate_counts_by_layer"],{"AC_VEI":12,"UN_VOL":1})
        self.assertEqual(gate["candidates_by_layer"]["UN_VOL"][0]["fid"],123)
        self.assertEqual(report["features"][-1]["locator_distances_m"],{})
        self.assertEqual(report["feature_inventory_scope"],"all_valid_selected_polygons")
