"""Finalize repaired VTK topology and provenance after all frame workers stop."""
from pathlib import Path
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['VTK_SMP_MAX_THREADS']='2'
import hashlib,json,shutil,subprocess,sys
import vtk
from repair_surface_tiles import PROJECT,VIEWER,SOURCE,PIPELINE,atomic_json
sys.path.insert(0,str(Path(__file__).parent/'viewer'))
from native_surface_lib import load_triangles

def main():
    repair=PROJECT/'surface_repair_20261003'
    status=json.loads((repair/'repair_progress.json').read_text())
    assert status['status']=='surfaces_repaired' and status['completed']==201
    manifest=json.loads((SOURCE/'manifest.json').read_text())
    assert len(manifest['frames'])==201 and manifest['status']=='ready'
    for frame in manifest['frames']:
        assert frame['conversion_pipeline']==PIPELINE and frame['tile_seam_boundary_points']==0
        for key in ('native_command','native_child_max_rss_kib','rss_scope'):frame.pop(key,None)
        if not frame.get('vtk_exact_merged'):
            path=SOURCE/frame['vtk_file'];mesh=load_triangles(path)
            assert mesh.GetNumberOfPoints()==frame['vertex_count'] and mesh.GetNumberOfPolys()==frame['triangle_count']
            tmp=path.with_suffix('.repair-tmp.vtk');w=vtk.vtkPolyDataWriter();w.SetFileTypeToBinary();w.SetFileName(str(tmp));w.SetInputData(mesh);assert w.Write()
            os.replace(tmp,path)
            with path.open('rb') as f:frame['vtk_sha256']=hashlib.file_digest(f,'sha256').hexdigest()
            frame['vtk_exact_merged']=True
            print('Welded portable VTK part',frame['part'],flush=True)
    atomic_json(SOURCE/'manifest.json',manifest)
    subprocess.run([sys.executable,str(PROJECT/'scripts/publish_review.py'),'--project',str(VIEWER)],check=True)
    for name in ('repair_surface_tiles.py','run_surface_repair.py','finalize_surface_repair.py'):
        shutil.copy2(Path(__file__).with_name(name),PROJECT/'provenance'/name)
    provenance=VIEWER/'provenance';provenance.mkdir(exist_ok=True)
    superseded=provenance/'superseded_full_domain_surface_export';superseded.mkdir(exist_ok=True)
    shutil.copy2(repair/'original_surface_manifest.json',superseded/'original_surface_manifest.json')
    for frame in manifest['frames']:
        old_log=SOURCE/f'surface_{frame["part"]:04d}.native.log'
        target_log=superseded/old_log.name
        if old_log.exists():
            if target_log.exists():raise FileExistsError(target_log)
            old_log.replace(target_log)
    (superseded/'README.txt').write_text('SUPERSEDED DIAGNOSTIC PROVENANCE: these logs and this catalog belong to the original full-domain surface export containing the missing wedge. They do not describe the corrected mesh files. Corrected native commands are in review/surface/manifest.json under native_tiles and in the tile0/tile1 logs. The CFD particle data was not changed.\n')
    for name in ('repair_surface_tiles.py','run_surface_repair.py','finalize_surface_repair.py'):
        shutil.copy2(Path(__file__).with_name(name),provenance/name)
    shutil.copy2(Path(__file__).parent/'viewer/native_surface_lib.py',provenance/'native_surface_lib.py')
    baseline=PROJECT/'cases/production_dp100_reef2aim/source_snapshot/baseline'
    target=provenance/'original_baseline_inputs';target.mkdir(exist_ok=True)
    for name in ('original_SOURCE_AND_LIMITS.md','carrierCode.js','old_sph_build.py','bed_dense.npz'):
        if (baseline/name).exists():shutil.copy2(baseline/name,target/name)
    atomic_json(repair/'metadata_finalized.json',dict(status='metadata_finalized',surface_frames=201,pipeline=PIPELINE,all_portable_vtk_exact_merged=True))
    # Root writes repair_finalized.json only after independent validation and
    # regenerated particle/surface comparison reports also finish.

if __name__=='__main__':main()
