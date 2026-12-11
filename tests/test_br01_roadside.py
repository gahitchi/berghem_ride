# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.br01_roadside import object_kind,source_local
class RoadsideTest(unittest.TestCase):
    def test_coordinates(self):
        self.assertEqual(source_local([102.,197.,250.],(100.,200.,240.)),[2.,10.,3.])
        for z in (0.,float("nan"),float("inf")):
            with self.assertRaises(ValueError):source_local([102.,197.,z],(100.,200.,240.))
    def test_exact_furniture_codes(self):
        self.assertEqual(object_kind("MN_ARR",{"mn_arr_ty":"010202"}),"lamp")
        self.assertEqual(object_kind("MN_ARR",{"mn_arr_ty":"0201","mn_arr_ty_d":"Panchina"}),"bench")
        self.assertEqual(object_kind("MN_ARR",{"mn_arr_ty":"0202","mn_arr_ty_d":"panchina"}),"unknown")
        self.assertEqual(object_kind("MN_ARR",{"mn_arr_ty":"01"}),"unknown")
        self.assertEqual(object_kind("ALBERO",{}),"tree")

    def test_surveyed_pole_not_inferred_lamp(self):
        from geo.br01_roadside import LAYERS
        self.assertIn("PALO",LAYERS)
        for attrs in ({},{"PALO_IMP":"08","PALO_QMAX":"376.3"},{"PALO_IMP":"020801"}):
            self.assertEqual(object_kind("PALO",attrs),"pole_unknown")
