# SPDX-License-Identifier: GPL-3.0-only
import unittest
import hashlib
from pathlib import Path
import subprocess
import tempfile
import zipfile
from geo.dbgt_probe import select,download_url,candidates,acquire_pinned,verify_pinned_archive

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

class PinnedAcquisitionTests(unittest.TestCase):
    data=b"synthetic member, not geographic data"
    expected=hashlib.sha256(data).hexdigest()

    def archive(self,path,data=None):
        with zipfile.ZipFile(path,"w") as z:
            z.writestr("dbgt.gpkg",self.data if data is None else data)

    def test_transient_retry_and_reuse(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"bergamo-dbgt.zip"
            calls=[]
            def transfer(url,path,limit,seconds):
                calls.append((limit,seconds))
                if len(calls)==1:
                    path.write_bytes(b"partial")
                    raise subprocess.CalledProcessError(28,["curl"])
                self.archive(path)
            attempts=[]
            r=acquire_pinned("https://example.invalid",target,attempts,self.expected,transfer)
            self.assertTrue(r["pinned_member_verified"])
            self.assertFalse(r["archive_reused"])
            self.assertEqual(len(calls),2)
            self.assertEqual(attempts[0]["bytes_received"],7)
            self.assertEqual(attempts[0]["status"],"transfer_failed")
            self.assertEqual(attempts[1]["status"],"verified")
            self.assertTrue(acquire_pinned("https://example.invalid",target,[],self.expected,transfer)["archive_reused"])
            self.assertEqual(len(calls),2)

    def test_changed_member_never_published(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"bergamo-dbgt.zip"
            attempts=[]
            def transfer(url,path,limit,seconds):
                self.archive(path,b"changed")
            with self.assertRaises(ValueError):
                acquire_pinned("https://example.invalid",target,attempts,self.expected,transfer)
            self.assertFalse(target.exists())
            self.assertEqual(len(attempts),1)
            self.assertEqual(attempts[0]["status"],"verification_failed")

    def test_invalid_cached_archive_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"bergamo-dbgt.zip"
            self.archive(target,b"changed")
            before=target.read_bytes()
            def transfer(*args):
                self.fail("cache mismatch must not download or overwrite")
            with self.assertRaises(ValueError):
                acquire_pinned("https://example.invalid",target,[],self.expected,transfer)
            self.assertEqual(target.read_bytes(),before)

    def test_permanent_failure_not_retried(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"bergamo-dbgt.zip"
            attempts=[]
            def transfer(*args):
                raise subprocess.CalledProcessError(22,["curl"])
            with self.assertRaises(subprocess.CalledProcessError):
                acquire_pinned("https://example.invalid",target,attempts,self.expected,transfer)
            self.assertEqual(len(attempts),1)
            self.assertFalse(target.exists())

    def test_duplicate_member_rejected(self):
        import warnings
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"bergamo-dbgt.zip"
            self.archive(target)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore",UserWarning)
                with zipfile.ZipFile(target,"a") as z:
                    z.writestr("dbgt.gpkg",self.data)
            with self.assertRaises(ValueError):
                verify_pinned_archive(target,self.expected)
