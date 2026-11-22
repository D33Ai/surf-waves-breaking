"""Diagnostic sections of every fluid particle in declared thin slabs."""
from pathlib import Path
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import argparse,json,subprocess,tempfile,csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import geometry

p=argparse.ArgumentParser();p.add_argument('--stage',required=True);p.add_argument('--part',type=int,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
project=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002');run=project/'runs'/a.stage
case=json.loads((project/'cases'/a.stage/'case_manifest.json').read_text());dp=case['dp_m']
geometry.REVISED_CFG.update(case['geometry']['revised_cfg'])
lines=(run/'RunPARTs.csv').read_text().splitlines();lines[0]=lines[0].lstrip('#')
row=next(r for r in csv.DictReader(lines,delimiter=';') if r.get('Part')==str(a.part))
sections=[dict(name='Centre through geometric nose',origin=np.array([.6,0]),direction=np.array([0.,1.]),span=(18,66)),dict(name='Centre through source profile anchor',origin=np.array([2.3,0]),direction=np.array([0.,1.]),span=(18,66))]
for side in ('west','east'):
    gs={g['name']:g for g in case['gauges']};inner=gs[f'{side}_30_inshore'];outer=gs[f'{side}_30_offshore'];crest=gs[f'{side}_30_crest']
    u=np.array([outer['x_m']-inner['x_m'],outer['y_m']-inner['y_m']]);u/=np.linalg.norm(u)
    sections.append(dict(name=side.title()+' arm at 30 m along peninsula',origin=np.array([crest['x_m'],crest['y_m']]),direction=u,span=(-18,24)))
clouds=[[] for s in sections]
a.out.parent.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory(dir=a.out.parent) as td:
    raw=Path(td)/'fields.raw';subprocess.run([str(project/'bin/native_fields'),'dump',str(run/'data'/f'Part_{a.part:04d}.bi4'),str(raw)],check=True)
    with raw.open('rb') as f:n,nb=map(int,np.frombuffer(f.read(8),'<u4'))
    x=np.memmap(raw,'<f8','r',offset=8,shape=(n,3));ids=np.memmap(raw,'<u4','r',offset=8+24*n,shape=(n,));v=np.memmap(raw,'<f4','r',offset=8+28*n,shape=(n,3))
    for start in range(0,n,250000):
        sl=slice(start,min(n,start+250000));m=ids[sl]>=nb;xx=x[sl][m];vv=v[sl][m]
        for i,s in enumerate(sections):
            r=xx[:,:2]-s['origin'];d=r@s['direction'];cross=r@np.array([-s['direction'][1],s['direction'][0]])
            use=(np.abs(cross)<=dp/2)&(d>=s['span'][0])&(d<=s['span'][1]);clouds[i].append(np.column_stack((d[use],xx[use,2],np.linalg.norm(vv[use],axis=1))))
    for arr in(x,ids,v):arr._mmap.close()
fig,axes=plt.subplots(4,1,figsize=(16,12),constrained_layout=True)
for s,chunks,ax in zip(sections,clouds,axes):
    cloud=np.vstack(chunks);d=np.linspace(*s['span'],800);xy=s['origin']+d[:,None]*s['direction'];z=geometry.bed(xy[:,0],xy[:,1])
    ax.fill_between(d,-5,z,color='#c4ae88');ax.plot(d,z,color='#6f5433',lw=1)
    sc=ax.scatter(cloud[:,0],cloud[:,1],c=cloud[:,2],s=3,cmap='viridis',vmin=0,vmax=12,rasterized=True)
    ax.set(xlim=s['span'],ylim=(-4.5,5),title=s['name']+f' | {len(cloud):,} native water points',ylabel='z (m)');ax.set_aspect('equal');ax.grid(alpha=.2);ax.axhline(0,color='#777777',lw=.5)
fig.colorbar(sc,ax=axes,label='Native speed (m/s), display range 0–12',shrink=.8)
fig.suptitle(f'wave_bending_with_tubing_waves pilot | actual saved t={float(row["TimeStep [s]"]):.6f} s | dp={dp:g} m\nEvery fluid point within a one-dp slab; no ID thinning or generated water surface. Bed is prescribed geometry.',fontsize=13)
fig.savefig(a.out,dpi=150);plt.close(fig);print(str(a.out))
