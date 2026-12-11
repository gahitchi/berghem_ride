# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.br01_surface_evidence import pavement_evidence

class PavementEvidenceTest(unittest.TestCase):
    def test_exact_legacy_codes(self):
        for code,kind in [("0201","paved"),("0202","unpaved"),("0291","unknown"),("01","unknown"),("2","unknown"),("None","unknown")]:
            row=pavement_evidence({"AC_VEI_FON":code})
            self.assertEqual(row["visual_class_candidate"],kind)
            self.assertFalse(row["friction_calibrated"])
            self.assertFalse(row["historical_schema_verified"])

    def test_conflict_and_provenance(self):
        row=pavement_evidence({"ac_vei_fon":"0201","ac_vei_fon_d":"non pavimentato","AC_VEI_ZON":"010205"})
        self.assertEqual(row["visual_class_candidate"],"unknown")
        self.assertEqual(row["raw_fields"]["AC_VEI_ZON"],"010205")
        self.assertEqual(pavement_evidence({})["visual_class_candidate"],"unknown")
        self.assertEqual(pavement_evidence({"AC_VEI_FON":"0201","AC_VEI_FON_D":"Pavimentato"})["visual_class_candidate"],"paved")

    def test_bad_field(self):
        with self.assertRaises(ValueError):
            pavement_evidence({"AC_VEI_FON":"0201","ac_vei_fon":"0202"})
