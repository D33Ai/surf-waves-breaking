"""Resume-safe surface-only repair. Original review ZIP remains recoverable."""
from pathlib import Path
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='2'
os.environ['VTK_SMP_MAX_THREADS']='2'
import concurrent.futures,datetime,hashlib,json,shutil,subprocess,sys,time
from repair_surface_tiles import PROJECT,VIEWER,SOURCE,BOUNDS,PIPELINE,atomic_json

WORK=PROJECT/'surface_repair_20261003'
PY=Path(sys.executable)
SCRIPT=Path(__file__).with_name('repair_surface_tiles.py')
STATUS=WORK/'repair_progress.json'

def stamp():return datetime.datetime.now(datetime.timezone.utc).isoformat()

def main():
    os.nice(10)
    backup=WORK/'original_surface_manifest.json'
    if not backup.exists():shutil.copy2(SOURCE/'manifest.json',backup)
    original=json.loads(backup.read_text())
    current=json.loads((SOURCE/'manifest.json').read_text())
    repaired={f['part']:f for f in current['frames'] if f.get('conversion_pipeline')==PIPELINE}
    frames=[dict(f,available=False) for f in original['frames']]
    for f in frames:
        if f['part'] in repaired:f.update(repaired[f['part']])
    manifest=dict(original,status='repairing',frames=frames,conversion_pipeline=PIPELINE,
      repair_started_utc=current.get('repair_started_utc',stamp()),tile_bounds=BOUNDS,
      method='DualSPHysics IsoSurface Kcorr=0.5 on two aligned native 3D output grids; all fluid particles remain input to each grid.',
      conversion='Append adjacent native tile triangles, merge exact coincident positions, compute normals; no smoothing, decimation, hole filling or particle filtering.',
      repair_reason='Full-domain native IsoSurface extraction omitted a spatial region. Restricted aligned reconstruction grids recover the intact native field.')
    state=dict(status='repairing_surfaces',started_utc=manifest['repair_started_utc'],total=len(frames),completed=len(repaired),native_cfd_unchanged=True)
    def publish():
        manifest['available_frames']=sum(bool(f.get('available')) for f in frames);manifest['updated_utc']=stamp()
        atomic_json(SOURCE/'manifest.json',manifest)
        subprocess.run([str(PY),str(PROJECT/'scripts/publish_review.py'),'--project',str(VIEWER)],check=True,stdout=subprocess.DEVNULL)
        state.update(completed=manifest['available_frames'],updated_utc=stamp());atomic_json(STATUS,state)
    def commit(part,folder):
        result=json.loads((folder/'result.json').read_text())
        assert result['conversion_pipeline']==PIPELINE and result['tile_seam_boundary_points']==0
        frame=next(f for f in frames if f['part']==part)
        for key in ('vertex_file','index_file','vtk_file'):
            source=folder/result[key];target=SOURCE/result[key];tmp=target.with_suffix(target.suffix+'.repair-tmp')
            shutil.copyfile(source,tmp);os.replace(tmp,target)
        for i in range(2):shutil.copyfile(folder/f'tile{i}.log',SOURCE/f'surface_{part:04d}.tile{i}.log')
        for key in ('native_command','native_child_max_rss_kib','rss_scope'):frame.pop(key,None)
        frame.update(result);frame['available']=True
        publish();print(f'Repaired {state["completed"]}/{len(frames)}: native part {part}',flush=True)
    # Publish the verified last frame first, so the reported missing region is
    # fixed immediately while the remaining sequence is reconstructed.
    if 200 not in repaired:commit(200,WORK/'final_proof')
    else:publish()
    order=[0,77,92,123,154,185]+list(range(len(frames)))
    order=list(dict.fromkeys(p for p in order if not frames[p].get('available')))
    def build(part):
        if shutil.disk_usage('/mnt/c').free<15*1024**3:raise RuntimeError('Less than 15 GiB host disk headroom')
        folder=WORK/'staging'/f'{part:04d}'
        folder.mkdir(parents=True,exist_ok=True)
        if not (folder/'result.json').exists():
            with (folder/'repair.log').open('w') as log:
                subprocess.run([str(PY),str(SCRIPT),'--part',str(part),'--out',str(folder)],stdout=log,stderr=subprocess.STDOUT,check=True)
        return part,folder
    # Two frame workers, each with two three-thread native children. Finished
    # intermediates are reclaimed after their verified files are published.
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        iterator=iter(order);pending={}
        for _ in range(2):
            part=next(iterator,None)
            if part is not None:pending[pool.submit(build,part)]=part
        while pending:
            done,_=concurrent.futures.wait(pending,return_when=concurrent.futures.FIRST_COMPLETED)
            for future in done:
                pending.pop(future);part,folder=future.result();commit(part,folder)
                # Only this run's temporary staging directory is removed;
                # original particles/checkpoints and original ZIP are retained.
                resolved=folder.resolve();base=(WORK/'staging').resolve()
                assert resolved.parent==base and resolved.name==f'{part:04d}'
                shutil.rmtree(resolved)
                part=next(iterator,None)
                if part is not None:pending[pool.submit(build,part)]=part
    assert len(frames)==201 and all(f.get('available') and f.get('conversion_pipeline')==PIPELINE for f in frames)
    manifest.update(status='ready',repair_completed_utc=stamp());state.update(status='surfaces_repaired')
    publish();print('All 201 surfaces repaired; native simulation unchanged.',flush=True)

if __name__=='__main__':
    try:main()
    except Exception as error:
        state=json.loads(STATUS.read_text()) if STATUS.exists() else {}
        state.update(status='repair_failed',error=str(error),updated_utc=stamp());atomic_json(STATUS,state);raise
