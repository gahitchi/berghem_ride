# SPDX-License-Identifier: GPL-3.0-only
"""Compare engine-order spectra of explicitly supplied, authorized WAV clips.

No network, no extraction of web media, no audio written. The operator must
select steady windows and supply RPM from tachometer/test metadata. Report
normalized spectral features only, not calibrated SPL or an impulse response.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import tempfile
import numpy as np
from scipy.io import wavfile
from scipy.signal import welch
from tools.c05_loop_bank import read_audio, SR

ORDERS=16

def analyze(x, rpm, start, end):
    if not all(map(math.isfinite,(rpm,start,end))) or not 900<=rpm<=12000 or start<0 or end-start<1.0 or end>len(x)/SR:
        raise ValueError("invalid steady window or RPM")
    seg=x[round(start*SR):round(end*SR)]
    seg=seg-seg.mean()
    rms=float(np.sqrt(np.mean(seg**2)))
    if rms<1e-5:
        raise ValueError("silent window")
    # Use SciPy Welch, not a bespoke spectral estimator. Resolution at
    # most 2 Hz; integrate neighboring bins around each firing order.
    nperseg=min(len(seg),SR)
    f,p=welch(seg,fs=SR,window="hann",nperseg=nperseg,noverlap=nperseg//2,scaling="density")
    df=float(f[1]-f[0])
    f0=rpm/120.0
    bandwidth=max(2.0*df,.04*f0)
    total=float(p.sum()*df)
    powers=[]
    for k in range(1,ORDERS+1):
        mask=np.abs(f-k*f0)<=bandwidth
        powers.append(float(p[mask].sum()*df))
    if powers[0]<=1e-14:
        raise ValueError("fundamental not resolved; verify RPM and segment")
    ratios=[10*math.log10(max(v,1e-16)/powers[0]) for v in powers]
    # Quarter-window RMS spread: useful for flagging acceleration/noise,
    # not proof that RPM was constant.
    blocks=np.array_split(seg,4)
    levels=[float(np.sqrt(np.mean(b*b))) for b in blocks]
    spread=20*math.log10(max(levels)/max(min(levels),1e-12))
    idx=np.where(np.abs(f-f0)<=max(4*df,.15*f0))[0]
    peak=float(f[idx[np.argmax(p[idx])]])
    return {"rpm_supplied":rpm,"start_s":start,"end_s":end,"expected_firing_hz":f0,"near_fundamental_peak_hz":peak,"frequency_resolution_hz":df,"order_db_relative_to_fundamental":ratios,"order_energy_fraction":min(1.0,sum(powers)/total),"quarter_rms_spread_db":spread,"rms_dbfs":20*math.log10(rms),"peak_dbfs":20*math.log10(max(float(np.max(np.abs(seg))),1e-12)),"level_is_not_spl":True}

def compare(stock,modified):
    if stock["rpm_supplied"]!=modified["rpm_supplied"]:
        raise ValueError("compare matched RPM windows only")
    return {"rpm":stock["rpm_supplied"],"modified_minus_stock_relative_order_db":[b-a for a,b in zip(stock["order_db_relative_to_fundamental"],modified["order_db_relative_to_fundamental"])],"not_transfer_function":True}

def self_test():
    t=np.arange(3*SR)/SR
    a=.3*np.sin(2*np.pi*50*t)+.15*np.sin(2*np.pi*100*t)
    b=.3*np.sin(2*np.pi*50*t)+.3*np.sin(2*np.pi*100*t)
    s=analyze(a,6000,0,3)
    m=analyze(b,6000,0,3)
    assert abs(s["near_fundamental_peak_hz"]-50)<1.01
    assert abs(s["order_db_relative_to_fundamental"][1]+6.0206)<.2
    assert abs(compare(s,m)["modified_minus_stock_relative_order_db"][1]-6.0206)<.2
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"fixture.wav"
        wavfile.write(path,SR,(a*32767).astype(np.int16))
        loaded=analyze(read_audio(path),6000,0,3)
        assert abs(loaded["order_db_relative_to_fundamental"][1]+6.0206)<.2
    for args in [(a,6000,0,.2),(a,0,0,3),(np.zeros_like(a),6000,0,3)]:
        try: analyze(*args)
        except ValueError: pass
        else: raise AssertionError("invalid window accepted")
    return {"scope":"c05_reference_analysis_contract","passed":True,"actual_zontes_analyzed":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--stock",type=Path)
    p.add_argument("--modified",type=Path)
    p.add_argument("--windows",type=Path,help="JSON array: rpm, stock_start_s, stock_end_s and optionally modified_start_s, modified_end_s")
    p.add_argument("--reference-id")
    p.add_argument("--permission-note",help="Record provenance and permitted analysis basis; not automatically verified")
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.self_test:
        print(json.dumps(self_test()))
        return
    if not all((a.stock,a.windows,a.reference_id,a.permission_note,a.output)):
        p.error("stock, windows, reference-id, permission-note, and output required")
    spec=json.loads(a.windows.read_text())
    if not isinstance(spec,list) or not 1<=len(spec)<=64:
        raise ValueError("window count")
    stock=read_audio(a.stock)
    modified=read_audio(a.modified) if a.modified else None
    rows=[]
    for w in spec:
        s=analyze(stock,float(w["rpm"]),float(w["stock_start_s"]),float(w["stock_end_s"]))
        row={"stock":s}
        if modified is not None:
            m=analyze(modified,float(w["rpm"]),float(w["modified_start_s"]),float(w["modified_end_s"]))
            row.update(modified=m,comparison=compare(s,m))
        rows.append(row)
    report={"scope":"c05_reference_order_analysis","reference_id":a.reference_id,"permission_note":a.permission_note,"stock_sha256":hashlib.sha256(a.stock.read_bytes()).hexdigest(),"modified_sha256":hashlib.sha256(a.modified.read_bytes()).hexdigest() if a.modified else None,"rpm_source":"operator supplied; not independently verified","acoustically_calibrated":False,"production_admitted":False,"results":rows}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("x") as f:json.dump(report,f,indent=2,allow_nan=False)
    print(json.dumps({"scope":report["scope"],"windows":len(rows),"passed":True,"production_admitted":False}))
if __name__=="__main__":main()
