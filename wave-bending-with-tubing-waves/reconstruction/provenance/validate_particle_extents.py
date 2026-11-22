"""Read every saved full particle field; record all-fluid extents and support margins."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
from pathlib import Path
import datetime,json
import numpy as np

ROOT=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002')
PARTICLES=ROOT/'viewer/production_reef2aim/review/particles'
OUT=Path('/mnt/c/Users/moore/Documents/Codex/2026-10-02/ok/work/wave_bending_with_tubing_waves_next/particle_extent_validation.json')
LOW=np.array([-100.8,-43.2,-4.2]);HIGH=np.array([100.8,73.2,8.04]);SUPPORT=.26

def main():
    os.nice(12)
    if hasattr(os,'sched_getaffinity'):
        cpus=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,cpus[-2:-1] or cpus[-1:])
    manifest=json.loads((PARTICLES/'manifest.json').read_text());rows=[]
    for frame in manifest['frames']:
        data=np.memmap(PARTICLES/frame['file'],'<f4','r',shape=(frame['point_count'],6))
        lo=np.full(3,np.inf);hi=np.full(3,-np.inf);total=0
        try:
            for start in range(0,len(data),250000):
                chunk=data[start:start+250000];fluid=chunk[chunk[:,5]==0,:3]
                if not len(fluid):continue
                total+=len(fluid);lo=np.minimum(lo,fluid.min(0));hi=np.maximum(hi,fluid.max(0))
        finally:data._mmap.close()
        if total!=frame['fluid_particles']:raise ValueError('Fluid count mismatch')
        margins=np.r_[lo-LOW-SUPPORT,HIGH-hi-SUPPORT]
        rows.append(dict(part=frame['part'],time_s=frame['time_s'],fluid_records_scanned=total,
            xyz_min_m=lo.tolist(),xyz_max_m=hi.tolist(),kernel_support_m=SUPPORT,
            padded_outer_grid_margins_m=dict(zip(['xmin','ymin','zmin','xmax','ymax','zmax'],margins.tolist())),
            all_fluid_plus_support_inside_outer_grid=bool((margins>=0).all())))
        print(json.dumps({'extent_part':frame['part'],'minimum_padded_margin_m':float(margins.min())}),flush=True)
    result=dict(status='passed' if all(f['all_fluid_plus_support_inside_outer_grid'] for f in rows) else 'review_required',
        method='All fluid positions from all20 unthinned full-particle derivative fields scanned in bounded chunks. Extents expanded by0.26m in each direction and checked against outer bounds of repaired grid; internal x=0 tile interface ignored.',
        outer_bounds_min_m=LOW.tolist(),outer_bounds_max_m=HIGH.tolist(),kernel_support_m=SUPPORT,
        frames=rows,completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    tmp=OUT.with_suffix('.json.tmp');tmp.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');os.replace(tmp,OUT)
    print(json.dumps({'extent_status':result['status'],'frames':len(rows),'report':str(OUT)}),flush=True)

if __name__=='__main__':main()
