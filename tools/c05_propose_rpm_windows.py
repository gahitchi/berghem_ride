# SPDX-License-Identifier: GPL-3.0-only
"""Propose steady RPM windows from local stock exhaust recordings.

Reuse OpenMCM2 autocorrelation and SciPy Welch order analysis.
Estimates are not tachometer measurements. Do not automatically fit or admit
them as stock calibration; octave/subharmonic errors remain possible.
"""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import numpy as np
from tools import openmcm2_engine_cycles as dsp
from tools.c05_reference_analysis import analyze, sha256_file, SR
from tools.c05_loop_bank import read_audio

WINDOW=2.0
STEP=1.0

def propose(x, offset=0.0):
    # Source may contain wind, speech, other vehicles, or mechanical orders.
    # A longer frame than the upstream cycle extractor improves low-RPM stability.
    filtered=dsp.shelf(x,lo=6.0,hi=1000.0)
    frames=np.asarray(dsp.f0_frames(filtered,900/120,12000/120,hop=.05,win=.4))
    if frames.size==0:
        return []
    rows=[]
    for start in range(0,max(0,int(len(x)/SR-WINDOW)+1),int(STEP)):
        end=start+WINDOW
        selected=frames[(frames[:,0]/SR>=start+.2)&(frames[:,0]/SR<=end-.2)]
        if len(selected)<20:
            continue
        good=selected[(selected[:,2]>=.55)&(selected[:,3]>=.002)]
        if len(good)<.85*len(selected):
            continue
        hz=float(np.median(good[:,1]))
        spread=float(np.percentile(abs(good[:,1]-hz),90)/hz)
        if spread>.025 or not 900<=hz*120<=12000:
            continue
        try:
            s=analyze(x,hz*120,start,end)
        except ValueError:
            continue
        if s["order_energy_fraction"]<.35 or s["quarter_rms_spread_db"]>6:
            continue
        if abs(s["near_fundamental_peak_hz"]-hz)>max(2*s["frequency_resolution_hz"],.04*hz):
            continue
        # Require actual energy in more than one order; otherwise a single
        # sinusoidal tone gives no basis to distinguish engine harmonics.
        ratios=s["order_db_relative_to_fundamental"]
        multi_order=sum(v>=-24 for v in ratios)>=2
        alternatives=[round(hz*120*f,1) for f in (.5,2.0) if 900<=hz*120*f<=12000]
        rows.append({"estimated_rpm":round(hz*120,1),"stock_start_s":offset+start,"stock_end_s":offset+end,
                     "relative_p90_frequency_deviation":spread,"autocorrelation_median":float(np.median(good[:,2])),
                     "multiple_resolved_orders":multi_order,"possible_octave_rpm":alternatives,
                     "order_energy_fraction":s["order_energy_fraction"],"rpm_independently_verified":False,
                     "review_required":True})
    return rows

def self_test():
    t=np.arange(4*SR)/SR
    # Strong fundamental plus second harmonic at known 6000 RPM.
    x=.3*np.sin(2*np.pi*50*t)+.12*np.sin(2*np.pi*100*t)
    rows=propose(x,12.0)
    assert rows and all(abs(r["estimated_rpm"]-6000)<100 for r in rows),rows
    assert all(r["review_required"] and not r["rpm_independently_verified"] and r["multiple_resolved_orders"] for r in rows)
    assert all(r["stock_start_s"]>=12 for r in rows)
    assert not propose(np.zeros_like(t))
    # A changing speed should not be mistaken for a steady window.
    y=.3*np.sin(2*np.pi*(20*t+8*t*t))
    assert not propose(y)
    return {"scope":"c05_rpm_window_proposal_contract","passed":True,"actual_zontes_analyzed":False,"fixture_windows":len(rows)}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--media",type=Path)
    p.add_argument("--start",type=float,default=0)
    p.add_argument("--seconds",type=float,default=30)
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.self_test:
        print(json.dumps(self_test()))
        return
    if not a.media or not a.media.is_file() or not a.output or not math.isfinite(a.start) or a.start<0 or not math.isfinite(a.seconds) or not 3<=a.seconds<=120:
        p.error("local media, output, nonnegative start and 3–120 seconds required")
    if not shutil.which("ffmpeg"):
        p.error("FFmpeg required")
    with tempfile.TemporaryDirectory(prefix="c05-rpm-") as d:
        path=Path(d)/"excerpt.wav"
        subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-ss",str(a.start),"-i",str(a.media.resolve()),"-t",str(a.seconds),"-map","0:a:0","-vn","-ac","1","-ar",str(SR),"-c:a","pcm_s16le",str(path)],check=True,timeout=90)
        samples=read_audio(path)
        rows=propose(samples,a.start)
    report={"scope":"c05_rpm_window_proposals","source_sha256":sha256_file(a.media),"requested_start_s":a.start,"decoded_seconds":len(samples)/SR,"rpm_independently_verified":False,"production_admitted":False,"windows":rows}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("x") as f:json.dump(report,f,indent=2,allow_nan=False)
    print(json.dumps({"scope":report["scope"],"candidate_windows":len(rows),"production_admitted":False}))
if __name__=="__main__":
    main()
