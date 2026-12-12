# SPDX-License-Identifier: GPL-3.0-only
"""Audition the licensed Yamaha donor through the actual Godot audio synth."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import wave

ROOT=Path(__file__).resolve().parents[1]
PAGE="https://commons.wikimedia.org/wiki/File:1_Hour_Relaxing_Motorcycle_Ride_Exhaust_Sound_Only.webm"
SOURCE="https://upload.wikimedia.org/wikipedia/commons/d/d4/1_Hour_Relaxing_Motorcycle_Ride_Exhaust_Sound_Only.webm"
CREDIT="Big Mark Moto, 1 Hour Relaxing Motorcycle Ride Exhaust Sound Only (2025-02-10), CC BY 3.0; decoded excerpts, cycle extraction and resynthesis; no endorsement"
ATTRIBUTION=f"""{CREDIT}
{PAGE}
Original: https://www.youtube.com/watch?v=HLwoTvs1lP0
License: https://creativecommons.org/licenses/by/3.0/
The donor bank and rendered recorded*.wav files adapt the source.
Experimental Yamaha XSR125 donor, NOT stock Zontes audio.
Spatial previews are pre-mixer mono sums, not 3D listener recordings.
"""
SCRIPTS=("exhaust_response","engine_loop_bank","harmonic_profile","zontes_v3_exhaust","ride_audio_synth","benchmark_ride_audio")

def run(cmd, timeout):
    subprocess.run([str(x) for x in cmd],cwd=ROOT,check=True,timeout=timeout)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument("--remote",action="store_true",help="direct public Commons original; stop if rate limited")
    source.add_argument("--source",type=Path,help="local copy of the documented CC BY source")
    p.add_argument("--godot",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--start",type=int,action="append",help="excerpt start seconds; default 15,600,1800")
    p.add_argument("--seconds",type=int,default=30)
    a=p.parse_args()
    starts=a.start or [15,600,1800]
    if not 1<=len(starts)<=3 or any(s<0 for s in starts) or not 5<=a.seconds<=40:
        p.error("1–3 nonnegative starts, 5–40 seconds per excerpt")
    godot=a.godot.expanduser().resolve()
    if not godot.is_file() or not os.access(godot,os.X_OK):
        p.error("Godot executable not found")
    if not shutil.which("ffmpeg"):
        p.error("FFmpeg is required")
    if a.source and not a.source.is_file():
        p.error("local source not found")
    out=a.output.expanduser().resolve()
    out.mkdir(parents=True,exist_ok=False)
    (out/"ATTRIBUTION.txt").write_text(ATTRIBUTION)
    with tempfile.TemporaryDirectory(prefix="c05-audition-") as tmp:
        tmp=Path(tmp)
        rows=[]
        combined=tmp/"donor.wav"
        with wave.open(str(combined),"wb") as w:
            w.setparams((1,2,32000,0,"NONE","not compressed"))
            for i,start in enumerate(starts):
                path=tmp/f"excerpt-{i}.wav"
                flags=["-user_agent","BergamoRide/0.1 (https://github.com/gahitchi/berghem_ride)","-rw_timeout","15000000"] if a.remote else []
                try:
                    run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error",*flags,"-ss",start,"-i",SOURCE if a.remote else a.source.resolve(),"-t",a.seconds,"-map","0:a:0","-vn","-ac","1","-ar","32000","-c:a","pcm_s16le",path],120)
                except subprocess.CalledProcessError:
                    raise SystemExit("Source decode failed. If rate limited, stop; use a local authorized copy later. No donor preview generated.")
                with wave.open(str(path),"rb") as r:
                    n=r.getnframes()
                    if (r.getnchannels(),r.getsampwidth(),r.getframerate())!=(1,2,32000) or n<(a.seconds-1)*32000:
                        raise ValueError("incomplete excerpt")
                    w.writeframes(r.readframes(n))
                w.writeframes(bytes(32000))
                rows.append({"start_s":start,"frames":n,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()})
        (out/"excerpts.json").write_text(json.dumps(rows,indent=2)+"\n")
        bank=out/"yamaha-proxy"
        run([sys.executable,"-m","tools.c05_loop_bank","--wav",combined,"--source-url",PAGE,"--license","CC-BY-3.0","--credit",CREDIT,"--output",bank],180)
        (bank/"ATTRIBUTION.txt").write_text(ATTRIBUTION)
        project=tmp/"project"
        project.mkdir()
        (project/"project.godot").write_text('config_version=5\n[application]\nconfig/name="C05 donor audition"\n[rendering]\nrenderer/rendering_method="gl_compatibility"\n')
        for s in SCRIPTS:
            shutil.copyfile(ROOT/"game"/(s+".gd"),project/(s+".gd"))
        listening=out/"listening"
        run([godot,"--headless","--path",project,"--script","res://benchmark_ride_audio.gd","--",bank,listening],90)
        report=json.loads((listening/"benchmark.json").read_text())
        if not report.get("passed") or len(report.get("results",[]))!=4:
            raise ValueError("missing benchmark pass")
        for mode in ("procedural","recorded","procedural-spatial","recorded-spatial"):
            with wave.open(str(listening/(mode+".wav")),"rb") as r:
                if (r.getnchannels(),r.getsampwidth(),r.getframerate(),r.getnframes())!=(1,2,24000,288000):
                    raise ValueError("preview PCM contract")
        (listening/"ATTRIBUTION.txt").write_text(ATTRIBUTION)
        print(json.dumps({"scope":"c05_yamaha_audition","passed":True,"production_admitted":False,"listening_directory":str(listening)}))
if __name__=="__main__":
    main()
