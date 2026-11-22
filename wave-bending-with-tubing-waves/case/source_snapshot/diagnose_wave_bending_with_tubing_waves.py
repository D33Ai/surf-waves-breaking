"""Bounded native particle audit. Report observations without claiming validation."""
import os
os.environ['OMP_NUM_THREADS']='2'
os.environ['OPENBLAS_NUM_THREADS']='1'
from pathlib import Path
import argparse,csv,json,re,subprocess,tempfile,xml.etree.ElementTree as ET
import numpy as np

def main():
    p=argparse.ArgumentParser();p.add_argument('--project',type=Path,required=True);p.add_argument('--run',type=Path,required=True);p.add_argument('--case',type=Path,required=True)
    a=p.parse_args();case=json.loads((a.case.parent/'case_manifest.json').read_text())
    with (a.run/'RunPARTs.csv').open() as f: rows=[r for r in csv.DictReader(f,delimiter=';') if r.get('Part','').isdigit()]
    expected=int(round(case['end_time_s']/case['output_dt_s']))+1
    rows.sort(key=lambda r:int(r['Part']))
    if [int(r['Part']) for r in rows] != list(range(expected)):
        raise ValueError('Native saved frame sequence is incomplete or duplicated')
    for row in rows:
        part=int(row['Part'])
        if abs(float(row['TimeStep [s]'])-part*case['output_dt_s'])>.001:
            raise ValueError('Saved frame time does not match requested native cadence')
        if not (a.run/'data'/f'Part_{part:04d}.bi4').is_file():
            raise ValueError('A native frame listed in the CSV is missing')
    integer=lambda s:int(s.replace(',',''))
    excluded=sum(integer(r['NpOut']) for r in rows)
    reported=re.search(r'Excluded particles\.+:\s*([0-9,]+)',(a.run/'Run.out').read_text(errors='replace'))
    if not reported or integer(reported.group(1))!=excluded:
        raise ValueError('Cumulative exclusions do not agree with the final native summary')
    wanted=sorted(set([0,len(rows)//4,len(rows)//2,3*len(rows)//4,len(rows)-1]+[min(range(len(rows)),key=lambda j:abs(float(rows[j]['TimeStep [s]'])-t)) for t in [6.,7.,8.,9.,10.,11.,12.,13.]]))
    result=dict(status='auditing',case=str(a.case),run=str(a.run),native_frames=len(rows),final_saved_time_s=float(rows[-1]['TimeStep [s]']),
        cumulative_exclusions=excluded,excluded_fraction=excluded/case['particle_counts']['Fluid'],
        method='All particles within selected native frames; no spatial/ID filtering for field extrema. Unexamined times may have other extrema.',frames=[],
        morphology_status='Requires visual 3D surface/particle review; no barrel or target-height claim from extrema.')
    dest=a.run/'native_audit.json'
    for j in wanted:
        row=rows[j];part=int(row['Part']);source=a.run/'data'/f'Part_{part:04d}.bi4'
        with tempfile.TemporaryDirectory(prefix='audit-',dir=a.run) as td:
            raw=Path(td)/'particles.raw'
            subprocess.run([str(a.project/'bin/native_fields'),'dump',str(source),str(raw)],check=True,stdout=subprocess.DEVNULL)
            with raw.open('rb') as f:n,nb=np.frombuffer(f.read(8),'<u4').astype(int)
            if raw.stat().st_size != 8+44*n:raise ValueError('Unexpected dump size')
            pos=np.memmap(raw,'<f8','r',offset=8,shape=(n,3));ids=np.memmap(raw,'<u4','r',offset=8+24*n,shape=(n,));vel=np.memmap(raw,'<f4','r',offset=8+28*n,shape=(n,3));rho=np.memmap(raw,'<f4','r',offset=8+40*n,shape=(n,))
            lo=np.full(3,np.inf);hi=-lo.copy();rmin=np.inf;rmax=-np.inf;vmax=0.;nf=0;bad=0
            for start in range(0,n,250000):
                sl=slice(start,min(start+250000,n));mask=ids[sl]>=nb;x=pos[sl][mask];v=vel[sl][mask];r=rho[sl][mask]
                if not len(x):continue
                nf+=len(x);bad+=int((~np.isfinite(x)).sum()+(~np.isfinite(v)).sum()+(~np.isfinite(r)).sum())
                lo=np.minimum(lo,x.min(axis=0));hi=np.maximum(hi,x.max(axis=0));rmin=min(rmin,float(r.min()));rmax=max(rmax,float(r.max()));vmax=max(vmax,float(np.linalg.norm(v,axis=1).max()))
            for arr in [pos,ids,vel,rho]:arr._mmap.close()
            frame=dict(part=part,time_s=float(row['TimeStep [s]']),source_particles=int(n),source_boundary=int(nb),source_water=nf,nonfinite_values=bad,
                density_range_kg_m3=[rmin,rmax],max_speed_m_s=vmax,bounds_min_m=lo.tolist(),bounds_max_m=hi.tolist(),speed_sound_ratio=vmax/case['sound_speed_m_s'])
            result['frames'].append(frame);dest.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(frame),flush=True)
    result['status']='complete';result['max_reviewed_speed_m_s']=max(f['max_speed_m_s'] for f in result['frames'])
    result['screening_pass']=all(f['nonfinite_values']==0 and f['speed_sound_ratio']<=.1 for f in result['frames']) and result['excluded_fraction']<.001
    result['screening_limits']='Finite field, c0>=10*sampled vmax, excluded fraction<0.1%; these engineering screening criteria do not establish convergence or physical accuracy.'
    gauge_summary=[]
    for gauge in sorted(a.run.glob('GaugesSWL_*.csv')):
        lines=gauge.read_text().splitlines();gauge_summary.append(dict(file=gauge.name,rows=len(lines),header=lines[:3]))
    result['gauge_files']=gauge_summary;dest.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='frames'},indent=2))
if __name__=='__main__':main()
