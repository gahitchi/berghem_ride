# SPDX-License-Identifier: GPL-3.0-only
import copy
import unittest
from geo.br01_native_motion import analyze, validate_trace, analyze_tracking, fixture_payload
from geo.world_mesh import Mesh, decode


def test_mesh():
    vertices=[];triangles=[]
    for part,(a,b) in enumerate(((0.,2.),(2.,5.))):
        i=len(vertices)
        vertices.extend([(a,0.,0.,i),(a,0.,2.,i+1),(b,0.,0.,i+2),(b,0.,2.,i+3)])
        triangles.extend([(i,i+1,i+2,0,part),(i+2,i+1,i+3,0,part)])
    return Mesh((0.,0.,0.),tuple(vertices),tuple(triangles))


def trace():
    rows=[]
    for tick in range(481):
        x=.25+tick/240*1.5
        w={"evaluated":tick>0,"contact":tick>0,"position":[x,.3,1.],
           "spin_rad_s":5.,"steer_rad":0.,"suspension_m":.4,
           "suspension_lambda_nms":4.,"longitudinal_lambda_nms":0.,
           "lateral_lambda_nms":0.,"point":[x,0.,1.],"normal":[0.,1.,0.]}
        rows.append({"scope":"jolt_road_candidate","tick":tick,"lean_assist":True,
                     "gameplay_verified":False,"zontes_admitted":False,"pitch_roll_limit":False,
                     "position":[x,.8,1.],"linear_velocity":[1.5,0.,0.],
                     "angular_velocity":[0.,0.,0.],"rotation_xyzw":[0.,0.,0.,1.],
                     "lean_rad":0.,"engine_rpm":0.,"clutch":0.,
                     "wheels":[copy.deepcopy(w),copy.deepcopy(w)]})
    return rows


class NativeMotionReceipt(unittest.TestCase):
    def test_trace_and_motion(self):
        rows=trace()
        validate_trace(rows,480,True)
        r=analyze(rows,test_mesh(),[.25,1.,1.,0.],2.)
        self.assertTrue(r["candidate_motion_passed"])
        self.assertEqual(r["wheel_contact_fraction"],[1.,1.])
        self.assertEqual(r["unmatched_contact_points"],[0,0])
        self.assertFalse(r["native_seam_identity_verified"])

    def test_bad_trace_and_contact_loss(self):
        rows=trace()
        rows[10]["tick"]=11
        with self.assertRaises(ValueError):validate_trace(rows,480,True)
        rows=trace()
        for row in rows[61:161]:row["wheels"][0]["contact"]=False
        validate_trace(rows,480,True)
        r=analyze(rows,test_mesh(),[.25,1.,1.,0.],2.)
        self.assertFalse(r["candidate_motion_passed"])
        self.assertEqual(r["longest_contact_loss_ticks"][0],100)

    def test_source_transition_not_native_identity(self):
        rows=trace()
        # Avoid an exactly ambiguous shared edge in the sampled coordinates.
        for r in rows:
            for w in r["wheels"]:w["point"][0]+=.001
        r=analyze(rows,test_mesh(),[.25,1.,1.,0.],2.)
        self.assertEqual(len(r["geometrically_correlated_source_part_transitions"][0]),1)
        self.assertFalse(r["native_seam_identity_verified"])

    def test_native_source_identity(self):
        rows=trace()
        mesh=test_mesh()
        for row in rows[1:]:
            for w in row["wheels"]:
                x=w["point"][0]
                part=0 if x<=2. else 1
                a,b=(0.,2.) if part==0 else (2.,5.)
                # At z=1 the diagonal lies at the part midpoint.
                w["contact_surface"]=1
                w["contact_triangle"]=2*part+int(x>(a+b)/2)
        r=analyze(rows,mesh,[.25,1.,1.,0.],2.,True)
        self.assertTrue(r["native_seam_identity_verified"])
        self.assertEqual(len(r["native_source_part_transitions"][0]),1)
        self.assertEqual(r["native_contact_identity_observations"],[421,421])
        rows[60]["wheels"][0]["contact_triangle"]=99
        with self.assertRaises(ValueError):
            analyze(rows,mesh,[.25,1.,1.,0.],2.,True)

    def test_endpoint_braking_vs_premature_abort(self):
        mesh=decode(fixture_payload())
        path=[(0.,0.),(8.,0.)]
        spawn=[0.,0.,1.,0.]
        base=trace()[1]
        for endpoint in (True,False):
            rows=[]
            for tick in range(2401):
                row=copy.deepcopy(base)
                # Isolate report logic, not a physical trajectory.
                x=.6775+((6.5 if endpoint else 4.)-.6775)*max(0.,min(1.,(tick-600)/900.))
                row.update(tick=tick,position=[x,.8,0.],
                           linear_velocity=[1.5 if 600<tick<=1500 else .03,0.,0.],
                           ignition={"firing":tick>=290,"starter_active":0<tick<290,
                                     "starter_interlocked":False,"battery_v":12.})
                for w in row["wheels"]:
                    w.update(contact=tick>0,evaluated=tick>0,point=[x,0.,0.],
                             contact_surface=1,contact_triangle=0 if x<=2 else 2)
                if tick>=601:
                    row["route"]={"steer":0.,"along_m":x,"remaining_m":8.-x,
                                  "offset_m":0.,"stop":tick>=1501}
                if tick>=1501:
                    row["controls"]={"throttle":0.,"clutch":0.,"front_brake":.5,"rear_brake":.35}
                rows.append(row)
            result=analyze_tracking(rows,mesh,spawn,path)
            self.assertEqual(result["brake_onset_tick"],1500)
            self.assertEqual(result["endpoint_stop_observed"],endpoint)
            self.assertEqual(result["candidate_motion_passed"],endpoint)
