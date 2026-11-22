"""All-fluid numerical check from a completed saved checkpoint."""
from pathlib import Path
import argparse,json,subprocess,tempfile,csv,os
os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np

p=argparse.ArgumentParser();p.add_argument('--stage',required=True);p.add_argument('--part',type=int);p.add_argument('--out',type=Path,required=True)
a=p.parse_args();project=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002')
run=project/'runs'/a.stage;case=json.loads((project/'cases'/a.stage/'case_manifest.json').read_text())
lines=(run/'RunPARTs.csv').read_text().splitlines();lines[0]=lines[0].lstrip('#')
rows=[r for r in csv.DictReader(lines,delimiter=';') if r.get('Part','').isdigit()]
row=next(r for r in reversed(rows) if a.part is None or int(r['Part'])==a.part);part=int(row['Part'])
a.out.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory(dir=a.out) as td:
    raw=Path(td)/'native.raw'
    subprocess.run([str(project/'bin/native_fields'),'dump',str(run/'data'/f'Part_{part:04d}.bi4'),str(raw)],check=True)
    with raw.open('rb') as f:n,nb=map(int,np.frombuffer(f.read(8),'<u4'))
    x=np.memmap(raw,'<f8','r',offset=8,shape=(n,3));ids=np.memmap(raw,'<u4','r',offset=8+24*n,shape=(n,));v=np.memmap(raw,'<f4','r',offset=8+28*n,shape=(n,3));r=np.memmap(raw,'<f4','r',offset=8+40*n,shape=(n,))
    lo=np.full(3,np.inf);hi=-lo.copy();rlo=np.inf;rhi=-np.inf;vmax=0.;bad=0;nf=0;hist=np.zeros(7,dtype=np.int64);fast=[]
    for start in range(0,n,250000):
        sl=slice(start,min(start+250000,n));m=ids[sl]>=nb;xx=x[sl][m];vv=v[sl][m];rr=r[sl][m]
        if not len(xx):continue
        nf+=len(xx);bad+=int((~np.isfinite(xx)).sum()+(~np.isfinite(vv)).sum()+(~np.isfinite(rr)).sum())
        lo=np.minimum(lo,xx.min(axis=0));hi=np.maximum(hi,xx.max(axis=0));rlo=min(rlo,float(rr.min()));rhi=max(rhi,float(rr.max()));vmax=max(vmax,float(np.linalg.norm(vv,axis=1).max()))
        hist+=np.histogram(rr,bins=[-np.inf,950,980,995,1005,1020,1050,np.inf])[0]
        speeds=np.linalg.norm(vv,axis=1)
        for k in np.argsort(speeds)[-8:]:fast.append(dict(speed=float(speeds[k]),position=xx[k].tolist(),velocity=vv[k].tolist(),density=float(rr[k])))
    for arr in(x,ids,v,r):arr._mmap.close()
report=dict(part=part,time_s=float(row['TimeStep [s]']),water_particles=nf,nonfinite_values=bad,density_range=[rlo,rhi],density_histogram_edges=['-inf',950,980,995,1005,1020,1050,'inf'],density_histogram_counts=hist.tolist(),max_speed_m_s=vmax,speed_sound_ratio=vmax/case['sound_speed_m_s'],bounds_min=lo.tolist(),bounds_max=hi.tolist(),cumulative_exclusions=sum(int(r['NpOut'].replace(',','')) for r in rows if int(r['Part'])<=part))
report['screening_pass']=bad==0 and report['speed_sound_ratio']<=.1 and report['cumulative_exclusions']/case['particle_counts']['Fluid']<.001
report['fastest_particles']=sorted(fast,key=lambda f:f['speed'],reverse=True)[:12]
(a.out/f'frame_{part:04d}.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
