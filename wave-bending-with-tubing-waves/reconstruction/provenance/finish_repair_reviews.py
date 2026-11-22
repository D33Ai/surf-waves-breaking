"""Bounded follow-on VTK and comparison refresh; leaves final ZIP gate to root."""
from pathlib import Path
import os,time,json,subprocess,sys
from repair_surface_tiles import PROJECT,VIEWER,atomic_json,stamp

def main():
    os.nice(12)
    if hasattr(os,'sched_getaffinity'):
        allowed=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,allowed[-2:])
    work=PROJECT/'surface_repair_20261003'
    while True:
        status=json.loads((work/'repair_progress.json').read_text())
        if status['status']=='repair_failed':raise RuntimeError(status.get('error','Repair failed'))
        if status['status']=='surfaces_repaired':break
        time.sleep(15)
    if not (work/'metadata_finalized.json').exists():
        subprocess.run([sys.executable,str(Path(__file__).with_name('finalize_surface_repair.py'))],check=True)
    env=os.environ.copy();env.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',VTK_SMP_MAX_THREADS='1')
    state=dict(status='refreshing_comparisons',completed=[],updated_utc=stamp());atomic_json(work/'comparison_progress.json',state)
    for part in [77,92,123,154,185,200]:
        target=VIEWER/'review'/f'comparison_{part:04d}'
        rebuilt=work/f'repaired_comparison_{part:04d}'
        backup=VIEWER/'provenance/superseded_full_domain_surface_export'/target.name
        assert VIEWER.resolve() in target.resolve().parents
        assert VIEWER.resolve() in backup.resolve().parents
        assert work.resolve() in rebuilt.resolve().parents
        command=[sys.executable,str(PROJECT/'scripts/compare_review.py'),
         '--particles',str(VIEWER/'review/particles'/f'frame_{part:04d}.bin'),
         '--surface',str(VIEWER/'review/surface'/f'surface_{part:04d}.vtk'),
         '--case',str(PROJECT/'cases/production_dp100_reef2aim/case_manifest.json'),
         '--out',str(rebuilt),'--time',str(part*.065)]
        with (work/f'comparison_{part:04d}.log').open('w') as log:
            subprocess.run(command,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
        assert not backup.exists()
        if target.exists():target.replace(backup)
        rebuilt.replace(target)
        state['completed'].append(part);state['updated_utc']=stamp();atomic_json(work/'comparison_progress.json',state)
        print('Refreshed particle/surface comparison',part,flush=True)
    state.update(status='comparisons_ready',updated_utc=stamp());atomic_json(work/'comparison_progress.json',state)

if __name__=='__main__':main()
