# SPDX-License-Identifier: GPL-3.0-only
import copy
import unittest
from geo.runtime_parity import compare,TICKS

def traces():
    a=dict(scope="native_fixture_trace",hz=240,gameplay_verified=False,samples=[
        dict(tick=t,position=[0,2,0],velocity=[0,0,0]) for t in TICKS])
    b=copy.deepcopy(a);b.update(scope="godot_fixture_trace",mesh_mirror_verified=True)
    return a,b
class RuntimeParityTests(unittest.TestCase):
    def test_exact(self):
        self.assertTrue(compare(*traces())["native_godot_parity_passed"])
    def test_precision(self):
        a,b=traces();b["samples"][2]["position"][1]+=1e-7
        self.assertLess(compare(a,b)["max_position_component_error_m"],1e-6)
    def test_mismatch(self):
        a,b=traces();b["samples"][2]["velocity"][1]=0.01
        with self.assertRaises(ValueError):compare(a,b)
    def test_tick(self):
        a,b=traces();b["samples"].pop()
        with self.assertRaises(ValueError):compare(a,b)
    def test_nan(self):
        a,b=traces();b["samples"][0]["position"][0]=float("nan")
        with self.assertRaises(ValueError):compare(a,b)
    def test_no_mirror(self):
        a,b=traces();b["mesh_mirror_verified"]=False
        with self.assertRaises(ValueError):compare(a,b)
