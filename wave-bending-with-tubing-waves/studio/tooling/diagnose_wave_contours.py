from pathlib import Path
import os,json,hashlib
os.environ['OMP_NUM_THREADS']='2';os.environ['VTK_SMP_MAX_THREADS']='2'
import numpy as np
import vtk
from vtk.util.numpy_support import vtk_to_numpy
from scipy.spatial import cKDTree
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
ROOT=Path(__file__).resolve().parents[1];D=ROOT/'work/wave_surface_diagnosis';OUT=ROOT/'outputs'
SOURCE=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002/viewer/production_reef2aim')
def mesh(path):
    r=vtk.vtkPolyDataReader();r.SetFileName(str(path));r.Update();p=vtk.vtkPolyData();p.DeepCopy(r.GetOutput());return p
def section(p,x):
    plane=vtk.vtkPlane();plane.SetOrigin(x,0,0);plane.SetNormal(1,0,0);c=vtk.vtkCutter();c.SetInputData(p);c.SetCutFunction(plane);c.Update();cut=c.GetOutput();v=vtk_to_numpy(cut.GetPoints().GetData())[:,1:3];lines=vtk_to_numpy(cut.GetLines().GetData());segments=[];i=0
    while i<len(lines):
        n=int(lines[i]);ids=lines[i+1:i+n+1];segments.extend([v[[a,b]] for a,b in zip(ids[:-1],ids[1:])]);i+=n+1
    return v,segments
raw=D/'frame158.raw';n,nb=map(int,np.fromfile(raw,dtype='<u4',count=2));assert n==35143586 and raw.stat().st_size==8+n*44
xyz=np.memmap(raw,'<f8',mode='r',offset=8,shape=(n,3));ids=np.memmap(raw,'<u4',mode='r',offset=8+n*24,shape=(n,));v=np.memmap(raw,'<f4',mode='r',offset=8+n*28,shape=(n,3))
xs=[-44.,-40.,-36.,-32.];particles={x:[] for x in xs}
for start in range(0,n,1000000):
    p=xyz[start:start+1000000];water=ids[start:start+1000000]>=nb
    for x in xs:
        keep=water&(abs(p[:,0]-x)<=.06)&(p[:,1]>3)&(p[:,1]<31)&(p[:,2]>-.4)&(p[:,2]<2.8)
        if keep.any():particles[x].append(p[keep,1:3])
coarse=mesh(SOURCE/'review/surface/surface_0158.vtk');fine=mesh(D/'fine_grid/shoulder_0158.vtk')
fig,axs=plt.subplots(4,1,figsize=(13,11),sharex=True,sharey=True);reports=[]
for ax,x in zip(axs,xs):
    p=np.concatenate(particles[x]);a,aseg=section(coarse,x);b,bseg=section(fine,x)
    keepa=(a[:,0]>3)&(a[:,0]<31)&(a[:,1]>-.3)&(a[:,1]<2.7);keepb=(b[:,0]>3)&(b[:,0]<31)&(b[:,1]>-.3)&(b[:,1]<2.7)
    dist=cKDTree(b[keepb]).query(a[keepa])[0]
    ax.scatter(p[:,0],p[:,1],s=2,color='#87979e',alpha=.6,label='All native water particles in this 12 cm slab')
    ax.add_collection(LineCollection(aseg,colors='#007990',linewidths=1.4,label='Current 12 cm reconstruction grid'))
    ax.add_collection(LineCollection(bseg,colors='#db8428',linewidths=.9,label='Diagnostic 6 cm grid; same particles and kernel'))
    ax.set_title(f'Native x = {x:g} m',loc='left',fontsize=10);ax.set_xlim(3,31);ax.set_ylim(-.3,2.6);ax.set_aspect('equal',adjustable='box');ax.grid(alpha=.2);ax.set_ylabel('Elevation (m)')
    reports.append({'x_m':x,'native_particles_in_slab':len(p),'slab_thickness_m':.12,'coarse_cut_points':int(keepa.sum()),'fine_cut_points':int(keepb.sum()),'coarse_to_fine_nearest_distance_median_m':float(np.median(dist)),'coarse_to_fine_nearest_distance_p95_m':float(np.percentile(dist,95))})
axs[0].legend(loc='upper left',fontsize=8);axs[-1].set_xlabel('Native y (m)');fig.suptitle('WB01: exact saved state 158 / 10.270 s\nNative particles and independent reconstruction-grid comparison; no solver or source geometry edits',fontsize=13);fig.tight_layout(rect=(0,0,1,.94));fig.savefig(OUT/'WB01_Shoulder_Reconstruction_Comparison.png',dpi=180)
report={'part':158,'time_s':10.27011061442507,'native_records':n,'water_records':n-nb,'particle_spacing_m':.1,'smoothing_length_m':.13,'support_radius_m':.26,'current_grid_m':.12,'diagnostic_grid_m':.06,'isovalue_Kcorr':.5,'same_native_input_and_kernel':True,'source_CFD_changed':False,'baseline_mesh_replaced':False,'sections':reports,'limitation':'Nearest contour distances and four local cuts are diagnostic comparisons, not physical convergence or experimental validation. Particle plots use every fluid record in each declared slab and plot window.'}
(OUT/'WB01_Shoulder_Diagnosis.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)
