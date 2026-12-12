# SPDX-License-Identifier: GPL-3.0-only
"""Fit independent periodic synthesis tables from numeric engine-order evidence.

No sample material or original phase is retained. Input is a stock-only A7
analysis report; output is an opt-in experimental profile, not a measured
exhaust transfer function. Do not mix incompatible RPM/load/mic conditions.
"""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import numpy as np
from tools.c05_reference_analysis import analyze, SR

N=256
ORDERS=16
# Same analytic phase convention as the existing procedural exhaust.
PHASE=-.22*np.arange(1,ORDERS+1)
BASE_SUM=sum(1/(k*(1+.12*k)) for k in range(1,9))

def fit(report, digest):
    if report.get("scope")!="c05_reference_order_analysis" or report.get("production_admitted") is not False:
        raise ValueError("unrecognized report")
    if not report.get("reference_id") or not report.get("permission_note"):
        raise ValueError("missing provenance")
    groups={}
    for row in report.get("results",[]):
        s=row["stock"]
        rpm=float(s["rpm_supplied"])
        ratios=np.asarray(s["order_db_relative_to_fundamental"],dtype=float)
        peak=float(s["near_fundamental_peak_hz"])
        fraction=float(s["order_energy_fraction"])
        spread=float(s["quarter_rms_spread_db"])
        resolution=float(s["frequency_resolution_hz"])
        if not (900<=rpm<=12000 and ratios.shape==(ORDERS,) and np.isfinite(ratios).all()
                and abs(ratios[0])<.1 and np.isfinite([peak,fraction,spread,resolution]).all()
                and 0<resolution<=2 and .35<=fraction<=1 and 0<=spread<=6
                and abs(peak-rpm/120)<=max(2*resolution,.04*rpm/120)):
            continue
        # Equal weight in power domain for repeated qualified RPM windows.
        groups.setdefault(rpm,[]).append(np.power(10,np.clip(ratios,-60,30)/10))
    if not 2<=len(groups)<=32:
        raise ValueError("need 2–32 distinct qualifying stock RPM anchors")
    rows=[]
    for rpm,values in sorted(groups.items()):
        power=np.median(np.asarray(values),axis=0)
        amp=np.sqrt(power)
        # Match the original synthesis's conservative coefficient budget.
        # This is not a measured amplitude, SPL, or calibrated gain.
        amp*=BASE_SUM/amp.sum()
        spectrum=np.zeros(N//2+1,dtype=complex)
        spectrum[1:ORDERS+1]=N*.5*amp*np.exp(1j*PHASE)
        table=np.fft.irfft(spectrum,n=N)
        if not np.isfinite(table).all() or abs(table).max()>BASE_SUM+1e-8:
            raise ValueError("table budget")
        rows.append({"rpm":rpm,"windows":len(values),"table":table.tolist()})
    return {"scope":"c05_independent_harmonic_profile","source_report_sha256":digest,"reference_id":report["reference_id"],"sample_count":N,"orders":ORDERS,"phase":"analytic, not copied","load_status":"not identified","gain_status":"normalized, not calibrated","production_admitted":False,"acoustically_calibrated":False,"anchors":rows}

def self_test():
    t=np.arange(3*SR)/SR
    rows=[]
    for rpm,ratio in ((3000,.25),(6000,.5),(9000,.8)):
        f=rpm/120
        x=.3*np.cos(2*np.pi*f*t)+.3*ratio*np.cos(4*np.pi*f*t)
        rows.append({"stock":analyze(x,rpm,0,3)})
    r={"scope":"c05_reference_order_analysis","reference_id":"synthetic-fixture-only","permission_note":"original generated signal","production_admitted":False,"results":rows}
    profile=fit(r,"0"*64)
    for row,ratio in zip(profile["anchors"],(.25,.5,.8)):
        spec=abs(np.fft.rfft(row["table"]))
        assert abs(spec[2]/spec[1]-ratio)<.002
        assert abs(spec[0])<1e-9
    try: fit(dict(r,results=rows[:1]),"0"*64)
    except ValueError: pass
    else: raise AssertionError("single anchor admitted")
    return profile

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report",type=Path)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.self_test:
        profile=self_test()
    else:
        if a.report is None:p.error("report required")
        if a.report.stat().st_size>1048576:raise ValueError("report budget")
        raw=a.report.read_bytes()
        profile=fit(json.loads(raw),hashlib.sha256(raw).hexdigest())
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("x") as f:json.dump(profile,f,allow_nan=False)
    print(json.dumps({"scope":"c05_independent_harmonic_fit","passed":True,"anchors":len(profile["anchors"]),"synthetic_fixture":a.self_test,"production_admitted":False}))
if __name__=="__main__":main()
