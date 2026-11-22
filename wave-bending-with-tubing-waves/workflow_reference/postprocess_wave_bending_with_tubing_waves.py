"""Completion-only native review for wave_bending_with_tubing_waves. Never launches another CFD."""
from pathlib import Path
import argparse,datetime,json,os,shutil,subprocess,time,zipfile,hashlib

def atomic(path,data):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n');tmp.replace(path)

def main():
    p=argparse.ArgumentParser();p.add_argument('--project',type=Path,required=True);p.add_argument('--run',type=Path,required=True)
    p.add_argument('--case',type=Path,required=True);p.add_argument('--viewer',type=Path,required=True);p.add_argument('--stage',required=True)
    a=p.parse_args();scripts=a.project/'scripts';py=Path(os.sys.executable);review=a.viewer/'review';review.mkdir(parents=True,exist_ok=True)
    status=json.loads((a.run/'status.json').read_text())
    if not status.get('solver_complete') or status.get('returncode')!=0:raise RuntimeError('Successful native completion is required')
    case=json.loads((a.case.parent/'case_manifest.json').read_text());dt=case['output_dt_s'];end=case['end_time_s']
    state=dict(status='auditing',stage=a.stage,started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    def update(**kw):state.update(kw);atomic(a.viewer/'export_progress.json',state)
    def publish():subprocess.run([str(py),str(scripts/'publish_review.py'),'--project',str(a.viewer)],check=True,stdout=subprocess.DEVNULL)
    def run(cmd,live=False):
        print('Running '+str(cmd),flush=True)
        proc=subprocess.Popen([str(c) for c in cmd])
        while proc.poll() is None:
            if live:publish()
            time.sleep(5)
        if proc.returncode:raise subprocess.CalledProcessError(proc.returncode,cmd)
        publish()
    try:
        run([py,scripts/'diagnose_wave_bending_with_tubing_waves.py','--project',a.project,'--run',a.run,'--case',a.case])
        shutil.copyfile(a.run/'native_audit.json',a.viewer/'native_audit.json')
        audit=json.loads((a.run/'native_audit.json').read_text())
        run([py,scripts/'export_gauge_review.py','--run',a.run,'--case',a.case,'--output',a.viewer/'gauges'])
        parts=sorted(set([0]+[int(round(t/dt)) for t in ([4,4.5,5,5.5,6,6.5,7,8,9,10,11,12,13] if a.stage=='pilot' else [4+v*.5 for v in range(19)])]))
        update(status='exporting_particles',particle_frames_requested=len(parts))
        run([py,scripts/'export_particles.py','--run',a.run,'--helper',a.project/'bin/native_fields','--case-xml',a.case.with_suffix('.xml'),
             '--output',review/'particles','--dp',case['dp_m'],'--parts',','.join(map(str,parts))],live=True)
        spacing=case['dp_m']*1.2
        surface=[py,scripts/'export_surface.py','--run',a.run,'--case-xml',a.case.with_suffix('.xml'),'--binary',a.project/'bin/IsoSurface_linux64',
                 '--output',review/'surface','--node-spacing',spacing,'--interval',0,'--start',0,'--end',end,'--threads',6]
        update(status='exporting_event_surfaces',surface_grid_spacing_m=spacing)
        preview=[int(round(t/dt)) for t in (5,6,8,10,12,13)]
        run(surface+['--parts',','.join(map(str,preview))],live=True)
        compare=scripts/'compare_review.py'
        if compare.exists():
            for part in preview:
                run([py,compare,'--particles',review/'particles'/f'frame_{part:04d}.bin','--surface',review/'surface'/f'surface_{part:04d}.vtk',
                     '--case',a.case.parent/'case_manifest.json','--out',review/f'comparison_{part:04d}','--time',part*dt])
        update(status='exporting_full_sequence')
        run(surface+['--parts','all'],live=True)
        catalog=json.loads((review/'surface/manifest.json').read_text())
        expected=int(round(end/dt))+1
        if [f['part'] for f in catalog['frames']]!=list(range(expected)) or not all(f.get('available') for f in catalog['frames']):raise RuntimeError('Surface time sequence is incomplete')
        for name in ('case_manifest.json','wave_bending_with_tubing_waves_Def.xml','wave_bending_with_tubing_waves.xml','wave_bending_with_tubing_waves.normals.json'):
            shutil.copyfile(a.case.parent/name,a.viewer/name)
        for path in a.case.parent.glob('Motion_*.dat'):
            shutil.copyfile(path,a.viewer/path.name)
        notes=a.project/'provenance'/'RUN_NOTES.md'
        if notes.exists():shutil.copyfile(notes,a.viewer/'RUN_NOTES.md')
        for name in ('Run.out','Run.csv','RunPARTs.csv','native_audit.json'):shutil.copyfile(a.run/name,a.viewer/name)
        for path in a.run.glob('GaugesSWL_*.csv'):shutil.copyfile(path,a.viewer/'gauges'/path.name)
        review_status='numerical_review_required' if audit.get('screening_pass') is False else 'ready'
        update(status=review_status,completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),native_frames=expected,numerical_screening_pass=audit.get('screening_pass'))
        publish()
        if a.stage=='production':
            out=Path('/mnt/c/Users/moore/Documents/Codex/2026-10-02/ok/outputs/wave_bending_with_tubing_waves_Beach_R1')
            archive=out/'wave_bending_with_tubing_waves_Beach_R1_Viewer_and_Results.zip';temp=archive.with_suffix('.zip.partial')
            if archive.exists():raise FileExistsError('Preserving existing review ZIP')
            portable=dict(status);portable.update(status='numerical_review_required' if audit.get('screening_pass') is False else 'review_ready',postprocess_status='ready',solver_running=False,eta_s=0,archive_snapshot=True,numerical_screening_pass=audit.get('screening_pass'))
            portable_case=json.loads((a.viewer/'case.json').read_text());portable_case.pop('related_views',None)
            with zipfile.ZipFile(temp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as z:
                for path in sorted(a.viewer.rglob('*')):
                    if not path.is_file() or path.name.endswith(('.tmp','.lock','.pyc')):continue
                    relative=Path('wave_bending_with_tubing_waves_Viewer')/path.relative_to(a.viewer)
                    if path.parent==a.viewer and path.name in ('status.json','progress.json'):z.writestr(str(relative),json.dumps(portable,indent=2))
                    elif path.parent==a.viewer and path.name=='case.json':z.writestr(str(relative),json.dumps(portable_case,indent=2))
                    else:z.write(path,relative)
                snapshot=a.case.parent/'source_snapshot'
                source_scripts=snapshot if snapshot.is_dir() else scripts
                for path in source_scripts.glob('*.py'):z.write(path,Path('Reproducibility')/path.name)
                for path in (source_scripts/'baseline').glob('*.json'):z.write(path,Path('Reproducibility/baseline')/path.name)
                z.writestr('NATIVE_DATA_LOCATION.txt',str(a.run/'data')+'\nAll original native checkpoints remain at this Ubuntu-24.04 path. This ZIP contains viewer exports; it is not a complete raw-data backup.\n')
            with zipfile.ZipFile(temp) as z:
                failure=z.testzip()
                if failure:raise IOError('ZIP verification failed: '+failure)
            temp.replace(archive)
            with archive.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
            archive.with_suffix('.zip.sha256').write_text(digest+'  '+archive.name+'\n')
            atomic(out/'completion.json',dict(status=portable['status'],archive=str(archive),bytes=archive.stat().st_size,sha256=digest,native_run=str(a.run),physical_validation=False,numerical_screening_pass=audit.get('screening_pass')))
    except Exception as error:
        update(status='failed',error=f'{type(error).__name__}: {error}')
        raise

if __name__=='__main__':main()
