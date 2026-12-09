# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.road_reference import Index,projection,sample_path,ids_response,read_batch,audit_matches
from geo.san_vigilio import PRIMARY
P=[550000,5061000,250];Q=[550010,5061000,251]
def feature(oid=1,a=P,b=Q,kind="di tronco carreggiata",level="a raso"):
    return {"attributes":{"OBJECTID":oid,"Tipo_ElementoStradale":kind,"Fondo":"pavimentato","Sede":level},
            "geometry":{"paths":[[a,b]]}}
class RoadTests(unittest.TestCase):
    def test_projection(self):
        d,t,xy=projection([550005,5061002],P,Q)
        self.assertEqual((d,t,xy),(2,.5,(550005.,5061000.)))
    def test_samples(self):
        self.assertEqual([s for p,s in sample_path([P,Q])],[0.,5.,10.])
    def test_ids(self):
        self.assertEqual(ids_response({"objectIds":[4,1]}),[1,4])
        with self.assertRaises(ValueError):ids_response({"objectIds":[1,1]})
    def test_batch(self):
        d=dict(geometryType="esriGeometryPolyline",hasZ=True,spatialReference={"wkid":32632},features=[feature()])
        self.assertEqual(len(read_batch(d,[1])),1)
        with self.assertRaises(ValueError):read_batch(d,[2])
    def test_z_interpolation(self):
        hits=Index([feature()]).candidates([550005,5061000])
        self.assertEqual(hits[0][2],250.5)
    def test_zero_z(self):
        i=Index([feature(a=[550000,5061000,0],b=[550010,5061000,0])])
        self.assertIsNone(i.candidates([550005,5061000])[0][2])
    def test_pedestrian(self):
        self.assertEqual(Index([feature(kind="pedonale")]).candidates([550005,5061000]),[])
    def test_ambiguity(self):
        paths={k:[[P,Q]] for k in PRIMARY}
        r=audit_matches(paths,[feature(),feature(2,[550000,5061000,260],[550010,5061000,261],level="su ponte/viadotto/cavalcavia")])
        self.assertEqual(r["street_coverage"][PRIMARY[0]]["ambiguous"],3)
        self.assertFalse(r["route_connectivity_verified"])
    def test_endpoint_interior(self):
        paths={k:[[P,Q]] for k in PRIMARY}
        paths[PRIMARY[1]]=[[[550005,5061000,0],[550005,5061010,0]]]
        r=audit_matches(paths,[feature()])
        self.assertEqual(r["junction_diagnostics"][0]["minimum_endpoint_to_polyline_m"],0)
        self.assertFalse(r["junction_diagnostics"][0]["connectivity_verified"])
