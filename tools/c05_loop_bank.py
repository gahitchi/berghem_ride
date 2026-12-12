# SPDX-License-Identifier: GPL-3.0-only
"""Build a diagnostic four-stroke single-cylinder loop bank using OpenMCM2 DSP.

No game assets, no automatic production admission. Input WAV is explicit.
The input's engine type and license must be reviewed independently.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import wave
import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly
from tools import openmcm2_engine_cycles as dsp

RPM=(1500,2500,3500,4500,6000,7500,9000,10500)
MAX_BYTES=64*1024*1024
SR=dsp.SR

def read_audio(path):
    if path.stat().st_size>MAX_BYTES:raise ValueError("input byte budget")
    rate,x=wavfile.read(path)
    if not 8000<=rate<=192000 or not 1<=len(x)/rate<=180:raise ValueError("source duration/rate")
    if x.ndim not in (1,2) or (x.ndim==2 and x.shape[1]>2):raise ValueError("channels")
    if x.dtype.kind=="i":x=x.astype(float)/float(2**(x.dtype.itemsize*8-1))
    elif x.dtype==np.uint8:x=(x.astype(float)-128)/128
    elif x.dtype.kind=="f":x=x.astype(float)
    else:raise ValueError("sample format")
    if not np.isfinite(x).all() or abs(x).max()>1.01:raise ValueError("invalid PCM")
    if x.ndim==2:x=x.mean(axis=1)
    g=math.gcd(rate,SR)
    return resample_poly(x,SR//g,rate//g)

def generate(pool,out,source):
    if len(pool)<12:raise ValueError("too few periodic cycles")
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    for load in ("pull_proxy","overrun_proxy"):
        for rpm in RPM:
            rng=np.random.default_rng(rpm+(100000 if load=="overrun_proxy" else 0))
            over=load=="overrun_proxy"
            # RPM/120 firing events/s, never use OpenMCM2's 125cc two-stroke preset.
            x=dsp.engine_loop(pool,rpm/120,2.,1.,rng,.1,.01)
            x=dsp.shelf(x,lo=20,hi=3200 if over else 7000)
            if not np.isfinite(x).all() or np.sqrt(np.mean(x*x))<1e-8:raise ValueError("invalid loop")
            name=f"{load}-{rpm}.wav"
            dsp.write(str(out/name),x,-22 if over else -16)
            with wave.open(str(out/name)) as w:
                if (w.getframerate(),w.getnchannels(),w.getsampwidth())!=(SR,1,2):raise ValueError("PCM contract")
                n=w.getnframes()
                pcm=np.frombuffer(w.readframes(n),dtype="<i2").astype(float)/32768
            k=round(2*rpm/120)
            realized=k*SR/n*120
            if abs(realized-rpm)>1 or not 0<abs(pcm).max()<1:raise ValueError("loop contract")
            rows.append({"file":name,"rpm":rpm,"scheduled_rpm":realized,"load":load,"frames":n,"sample_rate":SR,"sha256":hashlib.sha256((out/name).read_bytes()).hexdigest(),"nearest_source_cycle_rpm_error":float(min(abs(SR/p*120-rpm) for p,_ in pool)),"boundary_jump":float(abs(pcm[0]-pcm[-1]))})
    report={"scope":"c05_loop_bank_candidate","source":source,"upstream_commit":"2b9cae57bf07f68810819c2a43b0b676dbec7524","source_cycle_count":len(pool),"four_stroke":True,"load_labels_are_synthetic":True,"acoustically_calibrated":False,"production_admitted":False,"loops":rows}
    (out/"bank.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"scope":report["scope"],"loops":len(rows),"source_cycle_count":len(pool),"passed":True,"production_admitted":False}))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--wav",type=Path)
    p.add_argument("--source-url")
    p.add_argument("--license",choices=["CC0-1.0","CC-BY-4.0","CC-BY-3.0"])
    p.add_argument("--credit")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    if a.self_test:
        # Known 50 Hz synthetic fixture, no claim of actual engine acoustics.
        t=np.arange(SR*3)/SR
        x=.4*np.sin(2*np.pi*50*t)+.12*np.sin(2*np.pi*100*t)
        source={"kind":"synthetic_test"}
    else:
        if not all((a.wav,a.source_url,a.license,a.credit)):p.error("WAV, source URL, license and credit required")
        x=read_audio(a.wav)
        source={"kind":"unverified_engine_proxy","url":a.source_url,"license":a.license,"credit":a.credit,"input_sha256":hashlib.sha256(a.wav.read_bytes()).hexdigest()}
    pool=dsp.cycles(x,10.,95.,conf=.45,floor_db=-40)
    if a.self_test and (not pool or abs(np.median([SR/p for p,_ in pool])-50)>2):raise ValueError("fixture pitch")
    generate(pool,a.output,source)
if __name__=="__main__":main()
