# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import unittest
from geo.bike_evidence import audit,tire_dimensions
class EvidenceTests(unittest.TestCase):
    def load(self):
        return json.loads(Path("profiles/bikes/zontes-zt125-u-2024-evidence.json").read_text())
    def test_conflicts(self):
        result=audit(self.load())
        self.assertIn("rear_disc_diameter_m",result["discrepancies"])
        self.assertIn("seat_height_m",result["discrepancies"])
        self.assertIn("tank_l",result["discrepancies"])
        self.assertFalse(result["simulation_admitted"])
    def test_nominal_geometry(self):
        self.assertAlmostEqual(tire_dimensions("110/70-17")["nominal_unloaded_radius_m"],0.2929)
        self.assertAlmostEqual(tire_dimensions("130/70-17")["nominal_unloaded_radius_m"],0.3069)
        self.assertIsNone(tire_dimensions("110/70-17")["measured_loaded_radius_m"])
    def test_tire_reject(self):
        with self.assertRaises(ValueError):tire_dimensions("unknown")
    def test_variant_agreement_is_not_admission(self):
        r=audit(self.load())
        self.assertIn("peak_power_kw",r["cross_source_nominal_agreements"])
        self.assertFalse(r["variant_verified"])
        self.assertFalse(r["full_torque_curve_verified"])
    def test_bad_provenance(self):
        d=self.load();d["observations"][0]["source"]="file:///local"
        with self.assertRaises(ValueError):audit(d)
    def test_no_nan(self):
        d=self.load();d["observations"][0]["values"]["wheelbase_m"]=float("nan")
        with self.assertRaises(ValueError):audit(d)
    def test_no_forced_admission(self):
        d=self.load();d["admission"]=True
        with self.assertRaises(ValueError):audit(d)
