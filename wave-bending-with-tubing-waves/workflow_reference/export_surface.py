#!/usr/bin/env python3
"""Reconstruct full-width 3D native SPH interfaces without smoothing/decimation.

Uses the installed DualSPHysics IsoSurface tool and the proven exact-merge
converter bundled as native_surface_lib.py. Every saved native fluid particle
at the selected times is input; no heightfield or presentation wave is created.
"""
import os
os.environ.setdefault('OMP_NUM_THREADS','2')
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
os.environ.setdefault('VTK_SMP_MAX_THREADS','2')
import argparse, hashlib, json, shutil, subprocess, tempfile, resource
from pathlib import Path
import vtk
from native_surface_lib import (reconstruction_inputs,load_triangles,convert_mesh,
                               release_file_cache,CONVERSION_PIPELINE)
from export_particles import atomic_json,stamp,saved_rows,select_rows,number,surface_review_scope


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--case-xml',type=Path,required=True)
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--node-spacing',type=float,required=True)
    p.add_argument('--parts',default='all')
    p.add_argument('--interval',type=float,default=0)
    p.add_argument('--start',type=float,default=0)
    p.add_argument('--end',type=float,default=float('inf'))
    p.add_argument('--threads',type=int,default=2)
    p.add_argument('--native-timeout',type=float,default=7200)
    p.add_argument('--allow-stopped-review',action='store_true',help='Explicit selected parts from a stopped run, preserving incomplete-run provenance')
    a=p.parse_args()
    if a.node_spacing<=0 or not 1<=a.threads<=8:
        raise ValueError('Positive node spacing and 1–8 CPU threads required')
    a.run=a.run.resolve();a.output=a.output.resolve();a.output.mkdir(parents=True,exist_ok=True)
    status=json.loads((a.run/'status.json').read_text())
    review_scope=surface_review_scope(status,a.allow_stopped_review,a.parts)
    inputs=reconstruction_inputs(a.case_xml)
    dp=inputs['reconstruction_inputs']['particle_spacing_m']
    rows=select_rows(saved_rows(a.run),a.parts,a.interval,a.start,a.end)
    if not rows:raise ValueError('No native checkpoints selected')
    import fcntl
    with (a.output/'.export.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if hasattr(os,'nice'):os.nice(12)
        if hasattr(os,'sched_getaffinity'):
            allowed=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,allowed[-a.threads:])
        if hasattr(vtk,'vtkSMPTools'):vtk.vtkSMPTools.Initialize(a.threads)
        manifest_path=a.output/'manifest.json'
        old=json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
        if old and (old.get('run')!=str(a.run) or old.get('grid_spacing_m')!=a.node_spacing or old.get('conversion_pipeline')!=CONVERSION_PIPELINE):
            raise ValueError('Existing surface catalog has a different run, grid, or conversion pipeline')
        previous={f['part']:f for f in old.get('frames',[])}
        frames=list(previous.values())
        for row in rows:
            part=int(row['Part'])
            if part not in previous:
                frames.append(dict(part=part,time_s=float(row['TimeStep [s]']),source_water_particles=number(row['NpfSim']),
                                   fluid_particles=number(row['NpfSim']),available=False))
        frames.sort(key=lambda f:f['part'])
        manifest=dict(schema_version=2,status='exporting',run=str(a.run),dp_m=dp,grid_spacing_m=a.node_spacing,
                      node_spacing_m=a.node_spacing,requested_frame_interval_s=a.interval,requested_parts=a.parts,
                      title='wave_bending_with_tubing_waves · native unsmoothed water interface',method='DualSPHysics IsoSurface native SPH Kcorr=0.5 on a full 3D node grid',
                      surface_layout='position-normal-speed-float32-little-endian',vertex_stride_bytes=28,index_layout='uint32-little-endian-triangles',
                      mesh_smoothing=False,mesh_decimation=False,exact_vertex_merge_tolerance_m=0.,
                      conversion_pipeline=CONVERSION_PIPELINE,particle_selection='All native fluid particles at each selected saved time. No spatial selection or ID thinning.',
                      conversion='Native IsoSurface VTK saved alongside browser float32 xyz/normal/speed and uint32 indices. Exact coincident vertex merging only; no position smoothing.',
                      limitations=['Water interfaces adjacent to solid boundaries are included, not only the top free surface.',
                                   'The reconstruction grid and kernel threshold can alter thin-sheet and cavity topology.',
                                   'Mesh enclosed volume is diagnostic and is unreliable when open/nonmanifold edges are present.',
                                   'Water-only WCSPH does not resolve trapped-air compression, bubbles, or sub-particle spray.'],
                      native_tool=str(a.binary),native_tool_sha256=hashlib.sha256(a.binary.read_bytes()).hexdigest(),
                      frames=frames,created_utc=old.get('created_utc',stamp()),**inputs,**review_scope)
        def publish():
            manifest['available_frames']=sum(bool(f.get('available')) for f in frames)
            manifest['expected_frame_count']=len(frames);manifest['updated_utc']=stamp()
            atomic_json(manifest_path,manifest)
        publish()
        wanted={int(r['Part']) for r in rows}
        env=os.environ.copy();env['LD_LIBRARY_PATH']=str(a.binary.parent)+':'+env.get('LD_LIBRARY_PATH','');env['OMP_NUM_THREADS']=str(a.threads)
        try:
            for frame in frames:
                part=frame['part']
                if part not in wanted:continue
                if frame.get('available'):
                    valid=True
                    for stem,nbytes in [('vertex',frame['vertex_count']*28),('index',frame['index_count']*4)]:
                        path=a.output/frame[stem+'_file']
                        valid &= path.is_file() and path.stat().st_size==nbytes
                    if valid:continue
                actual_free=min(shutil.disk_usage(a.output).free,shutil.disk_usage('/mnt/c').free) if Path('/mnt/c').is_dir() else shutil.disk_usage(a.output).free
                if actual_free<4*1024**3:
                    raise RuntimeError('Less than 4 GiB disk headroom remains for native surface reconstruction')
                manifest['exporting_part']=part;publish()
                source=a.run/'data'/f'Part_{part:04d}.bi4'
                if not source.is_file():raise FileNotFoundError(source)
                source_before=source.stat()
                with tempfile.TemporaryDirectory(prefix=f'.iso-{part:04d}-',dir=a.output) as directory:
                    temporary=Path(directory)
                    command=[str(a.binary),'-dirdata',str(a.run/'data'),f'-first:{part}',f'-last:{part}',
                             '-filexml',str(a.case_xml),'-onlytype:+fluid,-bound',f'-threads:{a.threads}',
                             f'-distnode:{a.node_spacing}','-vars:vel','-saveiso',str(temporary/'water.vtk')]
                    with (a.output/f'surface_{part:04d}.native.log').open('w') as log:
                        subprocess.run(command,cwd=temporary,env=env,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=a.native_timeout)
                    source_after=source.stat()
                    if (source_before.st_size,source_before.st_mtime_ns)!=(source_after.st_size,source_after.st_mtime_ns):
                        raise RuntimeError('Native checkpoint changed during surface extraction')
                    candidates=list(temporary.glob('water*.vtk'))
                    if len(candidates)!=1:raise RuntimeError(f'Expected one native VTK surface, found {len(candidates)}')
                    vtk_path=a.output/f'surface_{part:04d}.vtk';os.replace(candidates[0],vtk_path)
                mesh=load_triangles(vtk_path);metadata=convert_mesh(mesh,a.output,part)
                metadata.update(vtk_file=vtk_path.name,native_command=command,grid_spacing_m=a.node_spacing,
                                native_child_max_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                                rss_scope='Maximum native child RSS observed by this exporter process through this frame; Linux KiB.')
                frame.update(metadata);publish();release_file_cache(vtk_path);release_file_cache(source)
                print(f'wave_bending_with_tubing_waves surface {part}: {frame["triangle_count"]:,} triangles at {frame["time_s"]:g}s; {manifest["available_frames"]}/{len(frames)}',flush=True)
            manifest['status']='ready';manifest.pop('exporting_part',None);publish()
        except Exception as error:
            manifest.update(status='failed',error=f'{type(error).__name__}: {error}');publish();raise


if __name__=='__main__':main()
