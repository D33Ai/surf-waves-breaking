from pathlib import Path
import argparse,datetime,hashlib,json,os,shutil,subprocess

PROJECT=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002')
SOURCE=Path('/mnt/c/Users/moore/Documents/Codex/2026-10-02/ok/work/wave_bending_with_tubing_waves_next')
OUTPUT=Path('/mnt/c/Users/moore/Documents/Codex/2026-10-02/ok/outputs/wave_bending_with_tubing_waves_Beach_R1')
PYTHON=Path('/home/user/SlabLabRuns/wedge-20260927-235303/Wedge_Slab_SPH/.venv/bin/python')

def main():
    p=argparse.ArgumentParser();p.add_argument('--stage',choices=['pilot','production'],required=True);p.add_argument('--dp',type=float,required=True);p.add_argument('--launch',action='store_true');p.add_argument('--variant',default='');p.add_argument('--tout',type=float)
    a=p.parse_args()
    if a.stage=='production' and a.launch:
        gate=PROJECT/'production_gate.json'
        if not gate.is_file():raise RuntimeError('Production awaits recorded pilot numerical and native visual review')
        decision=json.loads(gate.read_text())
        if not decision.get('approved_for_production'):raise RuntimeError('Pilot review does not approve production')
    if not PROJECT.exists():
        PROJECT.mkdir()
        for folder in ('bin','scripts','provenance','cases','runs','viewer'): (PROJECT/folder).mkdir()
        baseline=Path('/home/user/SlabLabRuns/Deathpeak_SPH3_20261002/bin')
        for src in baseline.iterdir():
            if src.is_file():
                dst=PROJECT/'bin'/src.name;shutil.copyfile(src,dst);dst.chmod(src.stat().st_mode)
        shutil.copytree(SOURCE/'baseline',PROJECT/'scripts/baseline')
        shutil.copytree(SOURCE/'baseline',PROJECT/'provenance/baseline')
        plan=dict(name='wave_bending_with_tubing_waves Beach R1',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),project=str(PROJECT),distro='Ubuntu-24.04',
            pilot_dp_m=.25,production_candidate_dp_m=.10,physical_end_time_s=13.,production_output_dt_s=.05,
            physical_changes=['Reef offset14→18m; taper0.18→0.10','Continuous 1:8 emerged peninsula beach','Confined numerical momentum damping behind first-impact corridor'],
            forcing='37 recessed hydraulic pistons retaining original reference commanded volumes and timings; changed effective generator, not resolved pneumatics',
            solver_sha256=hashlib.sha256((PROJECT/'bin/DualSPHysics5.4_linux64').read_bytes()).hexdigest(),
            scope='Full-scale basin, no mirrored half-domain or geometric/time scaling; water-only GPU SPH',
            production_gate='A completed new-geometry pilot, native numerical screening and actual surface/particle event review are required before production launch.')
        (PROJECT/'PLAN.json').write_text(json.dumps(plan,indent=2)+'\n')
    OUTPUT.mkdir(parents=True,exist_ok=True)
    for src in SOURCE.glob('*.py'):shutil.copyfile(src,PROJECT/'scripts'/src.name)
    for src in (SOURCE/'viewer').glob('*.py'):shutil.copyfile(src,PROJECT/'scripts'/src.name)
    if a.variant and (not a.variant.isalnum()):raise ValueError('Variant must be alphanumeric')
    suffix='_'+a.variant if a.variant else ''
    case_dir=PROJECT/'cases'/f'{a.stage}_dp{round(a.dp*1000):03d}{suffix}';case=case_dir/'wave_bending_with_tubing_waves';run=PROJECT/'runs'/case_dir.name
    viewer=PROJECT/'viewer'/(a.stage+suffix);viewer.mkdir(parents=True,exist_ok=True)
    for src in (SOURCE/'viewer').iterdir():
        if src.is_file() and src.suffix in ('.html','.js','.css','.md','.cmd','.py'):shutil.copyfile(src,viewer/src.name)
    env=os.environ.copy();env.update(OMP_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1',LD_LIBRARY_PATH=str(PROJECT/'bin'))
    tout=a.tout if a.tout is not None else (.1 if a.stage=='pilot' else .05)
    if tout<=0 or abs(13/tout-round(13/tout))>1.e-7:raise ValueError('Save interval must divide the13s window exactly')
    if not case_dir.exists():
        with (PROJECT/f'build_{a.stage}{suffix}.log').open('w') as log:
            subprocess.run([str(PYTHON),str(PROJECT/'scripts/build_wave_bending_with_tubing_waves.py'),'--out',str(case_dir),'--dp',str(a.dp),'--stage',a.stage,
                '--bin',str(PROJECT/'bin'),'--end','13','--tout',str(tout),'--sound','160'],env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    manifest=json.loads((case_dir/'case_manifest.json').read_text())
    if manifest['dp_m']!=a.dp or abs(manifest['output_dt_s']-tout)>1.e-9:raise RuntimeError('Prepared case differs from requested resolution or save interval')
    if not (case_dir/'source_snapshot').exists():
        shutil.copytree(PROJECT/'scripts',case_dir/'source_snapshot',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    manifest['related_views']=[dict(label='First reef pilot',href='../pilot_dbc/'),dict(label='Revised reef pilot',href='../pilot_reef2/')]
    (viewer/'case.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for name in ('bed_vertices.f32','bed_indices.u32'):shutil.copyfile(case_dir/name,viewer/name)
    post=[str(PYTHON),str(PROJECT/'scripts/postprocess_wave_bending_with_tubing_waves.py'),'--project',str(PROJECT),'--run',str(run),'--case',str(case),'--viewer',str(viewer),'--stage',a.stage]
    hook=PROJECT/f'postprocess_{a.stage}{suffix}.json';hook.write_text(json.dumps(post,indent=2)+'\n')
    launch=[str(PYTHON),str(PROJECT/'scripts/run_wave_bending_with_tubing_waves.py'),'--case',str(case),'--run',str(run),'--bin',str(PROJECT/'bin'),
        '--end','13','--tout',str(tout),'--cache-dir','/home/user/SlabLabRuns/single-peak-20261001/cuda_cache',
        '--project',str(PROJECT),'--viewer',str(viewer),'--stage',a.stage,'--postprocess-command',str(hook)]
    record=dict(project=str(PROJECT),stage=a.stage,case=str(case),run=str(run),viewer=str(viewer),particles=manifest['generated_particles'],water_particles=manifest['particle_counts']['Fluid'],dp_m=a.dp,launch=launch)
    if a.launch:
        if a.stage=='production':
            digest=hashlib.sha256((case_dir/'case_manifest.json').read_bytes()).hexdigest()
            if decision.get('production_case')!=str(case) or decision.get('production_manifest_sha256')!=digest:
                raise RuntimeError('Production pilot review does not match this exact prepared case')
        if run.exists():raise FileExistsError('Preserving existing run directory')
        with (PROJECT/f'supervisor_{a.stage}{suffix}.log').open('w') as log:
            child=subprocess.Popen(launch,cwd=PROJECT,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True,env=env)
        record['supervisor_pid']=child.pid
    (OUTPUT/f'{a.stage}{suffix}_location.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps(record,indent=2),flush=True)

if __name__=='__main__':main()
