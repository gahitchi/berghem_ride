# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.world_mesh import Mesh,encode
from geo.zone_visual_terrain import build,footprints
import shapely
from shapely.geometry import Point

def square(x,z,size,y):
    return Mesh((0.,0.,0.),((x,y,z,0),(x,y,z+size,1),(x+size,y,z+size,2),(x+size,y,z,3)),((0,1,2,0,0),(0,2,3,0,0)))

class ZoneVisualTerrain(unittest.TestCase):
    def test_exclude_ground_not_underpass(self):
        terrain=square(0.,0.,10.,0.)
        road=square(1.,1.,2.,1.)
        ground=square(4.,4.,2.,3.)
        overhead=square(7.,7.,2.,4.)
        groups={"terrain":[("dtm",terrain)],"road":[("road",road)],"buildings":[("ground",ground),("overhead",overhead)]}
        records=[{"id":"ground","layer":"UN_VOL","portion":"01"},{"id":"overhead","layer":"UN_VOL","portion":"04"}]
        before={k:[encode(q) for _,q in v] for k,v in groups.items()}
        out,r=build(groups,terrain.origin,records)
        surface=shapely.union_all([p for _,q in out for p in footprints(q)])
        self.assertFalse(surface.covers(Point(2.,2.)))
        self.assertFalse(surface.covers(Point(5.,5.)))
        self.assertTrue(surface.covers(Point(8.,8.)))
        self.assertTrue(all(v[1]==0. for _,q in out for v in q.vertices))
        self.assertEqual(before,{k:[encode(q) for _,q in v] for k,v in groups.items()})
        self.assertEqual(r["ground_supported_parts_masked"],1)
        self.assertFalse(r["terrain_collision"])
        self.assertFalse(r["terrain_registration_verified"])
    def test_missing_ground_id_fails(self):
        groups={"terrain":[("dtm",square(0.,0.,10.,0.))],"road":[("road",square(1.,1.,2.,1.))]}
        with self.assertRaises(ValueError):
            build(groups,(0.,0.,0.),[{"id":"missing","layer":"UN_VOL","portion":"01"}])
