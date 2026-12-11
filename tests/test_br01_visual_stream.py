# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.br01_visual_stream import eligible

class RideVisualStreamTests(unittest.TestCase):
    def test_collision_layers_remain_resident(self):
        groups={k:[k] for k in ("road","pedestrian","buildings","terrain","walls","retaining")}
        self.assertEqual(set(eligible(groups,True,True)),{"walls","retaining","terrain"})
        self.assertEqual(set(eligible(groups,False,False)),{"walls","retaining","buildings"})
        self.assertEqual(eligible({"road":[1],"pedestrian":[2]}),{})
