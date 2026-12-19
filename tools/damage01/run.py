# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import argparse, subprocess, os
from tools.c04.ride_session import corridor_command, load_preview_manifest

p=argparse.ArgumentParser()
p.add_argument('mode',choices=['ride','smoke','test','render'])
p.add_argument('profile',choices=['physics03','elastic','damage'])
p.add_argument('--package',type=Path,default=Path('../repo/output/cycle08/owner-review'))
p.add_argument('--start',default='mura-east')
p.add_argument('--godot',type=Path,default=Path('../toolchain/Godot_v4.4.1-stable_linux.x86_64'))
p.add_argument('--out',type=Path)
p.add_argument('--software',action='store_true')
a=p.parse_args()
root=a.package.resolve()
m,digest=load_preview_manifest(root)
args=['--headless'] if a.mode in ('test','smoke') else ['--resolution','1920x1080','--disable-vsync']
if a.software:args+=['--rendering-method','gl_compatibility']
if a.mode=='ride':entry=['res://jolt_bike_viewer.tscn']
elif a.mode=='smoke':entry=['--script','res://qualify_colle_aperto.gd']
else:
    entry=['--script','res://qualify_damage01.gd']
    if not a.out:p.error('supply --out')
    a.out.mkdir(parents=True,exist_ok=False)
    os.environ['DAMAGE_OUTPUT']=str(a.out.resolve())
cmd=corridor_command(a.godot,root,m,digest,a.start,args,entry,physics03=True)
if a.profile!='physics03':cmd+=['--'+a.profile+'-01']
raise SystemExit(subprocess.call(cmd))
