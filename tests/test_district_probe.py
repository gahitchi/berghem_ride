# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.district_probe import audit,normalize_name

def feature(name="Città Alta"):
    return {"type":"Feature","properties":{"A_SCOM_NOM":name,"CODICE_BG":1},
        "geometry":{"type":"Polygon","coordinates":[[[9.66,45.70],[9.67,45.70],[9.67,45.71],[9.66,45.71],[9.66,45.70]]]}}
def collection(*features):
    return {"type":"FeatureCollection","features":list(features)}
class DistrictTests(unittest.TestCase):
    def test_name(self):
        self.assertEqual(normalize_name(" CITTA' ALTA "), "citta alta")
    def test_audit(self):
        r=audit(collection(feature(),feature("Other")))
        self.assertTrue(r["piazza_vecchia_inside"])
        self.assertGreater(r["projected_area_m2"],0)
        self.assertFalse(r["game_scope_approved"])
        self.assertFalse(r["redistribution_rights_verified"])
    def test_ambiguous(self):
        with self.assertRaises(ValueError):audit(collection(feature(),feature()))
    def test_missing(self):
        with self.assertRaises(ValueError):audit(collection(feature("Other")))
    def test_bad_crs(self):
        d=collection(feature());d["crs"]={"properties":{"name":"EPSG:3857"}}
        with self.assertRaises(ValueError):audit(d)
    def test_truncated(self):
        d=collection(feature());d["exceededTransferLimit"]=True
        with self.assertRaises(ValueError):audit(d)
    def test_wrong_location(self):
        f=feature()
        f["geometry"]["coordinates"]=[[[9.7,45.7],[9.71,45.7],[9.71,45.71],[9.7,45.71],[9.7,45.7]]]
        with self.assertRaises(ValueError):audit(collection(f))
