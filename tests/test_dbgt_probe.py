# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.dbgt_probe import select,download_url,candidates

class DBGTTests(unittest.TestCase):
    def row(self,code="016024",name="BERGAMO"):
        return {"features":[{"attributes":{"COD_ISTATN":code,"NOME_COM":name,"ANNO_RIL_AGG":"2018","DOWNLOAD":"https://www.cartografia.servizirl.it/data/BERGAMO.zip"}}]}
    def test_exact(self):
        self.assertEqual(select(self.row())["ANNO_RIL_AGG"],"2018")
    def test_unpadded(self):
        self.assertEqual(select(self.row("16024"))["NOME_COM"],"BERGAMO")
    def test_wrong_city(self):
        with self.assertRaises(ValueError):select(self.row("016025"))
    def test_ambiguous(self):
        a=self.row();a["features"]*=2
        with self.assertRaises(ValueError):select(a)
    def test_municipal_link(self):
        self.assertEqual(download_url("http://www.cartografia.servizirl.it/data/BERGAMO.zip"),"https://www.cartografia.servizirl.it/data/BERGAMO.zip")
    def test_province_rejected(self):
        with self.assertRaises(ValueError):download_url("https://www.cartografia.servizirl.it/PROV_BERGAMO.zip")
    def test_wrong_host(self):
        with self.assertRaises(ValueError):download_url("https://servizirl.it.example.org/BERGAMO.zip")
    def test_padded_code(self):
        self.assertEqual(select(self.row(" 016024 "))["NOME_COM"],"BERGAMO")
    def test_name_candidate_with_wrong_code(self):
        a=self.row();a["features"]+=self.row("016025")["features"]
        self.assertEqual(select(a)["COD_ISTATN"],"016024")
    def test_observed_regional_code(self):
        a=self.row("03016024")
        a["features"][0]["attributes"].update(BELFIORE="A794",COD_PRO=16)
        self.assertEqual(select(a)["COD_ISTATN"],"03016024")
    def test_regional_identity_mismatch(self):
        a=self.row("03016024")
        a["features"][0]["attributes"].update(BELFIORE="WRONG",COD_PRO=16)
        with self.assertRaises(ValueError):select(a)
    def test_observed_package_route(self):
        u="https://www.geoportale.regione.lombardia.it/rlregis_download/service/package?dbId=514&cod=16024"
        self.assertEqual(download_url(u),u)
        for q in ["dbId=514&cod=16","dbId=515&cod=16024","dbId=514&cod=16024&cod=16"]:
            with self.assertRaises(ValueError):download_url(u.split("?")[0]+"?"+q)
    def test_diagnostics(self):
        a=self.row("unexpected")
        self.assertEqual(candidates(a)["feature_count"],1)
        self.assertEqual(candidates(a)["records"][0]["COD_ISTATN"],"unexpected")
