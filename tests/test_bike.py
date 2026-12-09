# SPDX-License-Identifier: GPL-3.0-only
import json
import unittest
from pathlib import Path
from geo.bike_profile import admission
class BikeTests(unittest.TestCase):
    def test_unverified_rejected(self):
        p=json.loads(Path("profiles/bikes/zontes-zt125-u-2024.json").read_text())
        r=admission(p)
        self.assertFalse(r["simulation_admitted"])
        self.assertIn("mass_kg",r["missing"])
    def test_flag_cannot_admit(self):
        self.assertFalse(admission({"simulation_admitted":True})["simulation_admitted"])
