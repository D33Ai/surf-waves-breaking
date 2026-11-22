"""Reconstruct saved CFD with bounded native grids; never run/change the solver."""
from pathlib import Path
import os
os.environ['OMP_NUM_THREADS']='3'
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['VTK_SMP_MAX_THREADS']='2'
import argparse,concurrent.futures,hashlib,json,shutil,subprocess,sys,time
import numpy as np
import vtk
from vtk.util.numpy_support import vtk_to_numpy
sys.path.insert(0,str(Path(__file__).parent/'viewer'))
from native_surface_lib import load_triangles,convert_mesh,atomic_json,stamp

PROJECT=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002')
VIEWER=PROJECT/'viewer/production_reef2aim'
SOURCE=VIEWER/'review/surface'
BOUNDS=[(-100.8,-43.2,-4.2,0.,73.2,8.04),(0.,-43.2,-4.2,100.8,73.2,8.04)]
PIPELINE='native-isosurface-aligned-two-tiles-exact-merge-v3'

def reconstruct(part,out):
    out.mkdir(parents=True,exist_ok=True)
    commands=[];logs=[]
    def tile(i,bounds):
        command=[str(PROJECT/'bin/IsoSurface_linux64'),'-dirdata',str(PROJECT/'runs/production_dp100_reef2aim/data'),
          f'-first:{part}',f'-last:{part}','-filexml',str(PROJECT/'cases/production_dp100_reef2aim/wave_bending_with_tubing_waves.xml'),
          '-onlytype:+fluid,-bound','-threads:3','-distnode:0.12','-vars:vel',
          '-iso_limits:'+':'.join(map(str,bounds)),'-saveiso',str(out/f'tile{i}.vtk')]
        env=os.environ.copy();env['LD_LIBRARY_PATH']=str(PROJECT/'bin')
        with (out/f'tile{i}.log').open('w') as log:
            subprocess.run(command,cwd=out,env=env,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=600)
        return command,out/f'tile{i}_{part:04d}.vtk'
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda x:tile(*x),enumerate(BOUNDS)))
    append=vtk.vtkAppendPolyData();native=[]
    for command,path in results:
        reader=vtk.vtkPolyDataReader();reader.SetFileName(str(path));reader.ReadAllScalarsOn();reader.ReadAllVectorsOn();reader.Update()
        data=vtk.vtkPolyData();data.DeepCopy(reader.GetOutput());append.AddInputData(data)
        native.append(dict(command=command,bounds=data.GetBounds(),points=data.GetNumberOfPoints(),triangles=data.GetNumberOfPolys(),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    append.Update()
    vtk_path=out/f'surface_{part:04d}.vtk'
    writer=vtk.vtkPolyDataWriter();writer.SetFileName(str(vtk_path));writer.SetFileTypeToBinary();writer.SetInputData(append.GetOutput());assert writer.Write()
    mesh=load_triangles(vtk_path)
    points=vtk_to_numpy(mesh.GetPoints().GetData())
    edges=vtk.vtkFeatureEdges();edges.SetInputData(mesh);edges.BoundaryEdgesOn();edges.NonManifoldEdgesOff();edges.FeatureEdgesOff();edges.ManifoldEdgesOff();edges.Update()
    ep=edges.GetOutput();ecoords=vtk_to_numpy(ep.GetPoints().GetData()) if ep.GetNumberOfPoints() else np.empty((0,3))
    seam_edge_points=int((np.abs(ecoords[:,0])<1e-5).sum())
    # Interior tile cut must close exactly. Actual fluid free edges away from
    # the join remain reported rather than filled or smoothed.
    if seam_edge_points:raise RuntimeError(f'Unjoined tile seam: {seam_edge_points} boundary-edge points')
    # The portable VTK and browser buffers must have the same exact-merged
    # topology, including the shared tile seam.
    writer.SetInputData(mesh);assert writer.Write()
    meta=convert_mesh(mesh,out,part)
    meta.update(vtk_file=vtk_path.name,grid_spacing_m=.12,conversion_pipeline=PIPELINE,native_tiles=native,
      vtk_exact_merged=True,vtk_sha256=hashlib.sha256(vtk_path.read_bytes()).hexdigest(),
      tile_bounds=BOUNDS,tile_seam_boundary_points=seam_edge_points,
      reconstruction_note='All native fluid input in each tile; common 0.12 m grid; adjacent output limits meet at x=0. Appended native triangles, exact coincident merge only. No spatial particle filter, smoothing, hole fill or simulated data change.',
      northeast_top_counts={str(lo):int(((points[:,0]>=lo)&(points[:,0]<lo+10)&(points[:,1]>25)&(points[:,1]<55)&(points[:,2]>-.5)).sum()) for lo in range(30,90,10)})
    atomic_json(out/'result.json',meta)
    return meta

def main():
    p=argparse.ArgumentParser();p.add_argument('--part',type=int,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    start=time.time();meta=reconstruct(a.part,a.out)
    print(json.dumps(dict(seconds=time.time()-start,part=a.part,**{k:meta[k] for k in ['vertex_count','triangle_count','bounds','tile_seam_boundary_points','northeast_top_counts','enclosed_mesh_volume_m3']}),indent=2))

if __name__=='__main__':main()
