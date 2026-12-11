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
