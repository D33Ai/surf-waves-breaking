"""Read-only geometry comparison and discretization estimates, not a CFD result."""
from pathlib import Path
import json
import sys
import numpy as np
import geometry as g

OUT = Path(__file__).resolve().parent
dx = float(sys.argv[1]) if len(sys.argv)>1 else .4
xs = np.arange(g.BOUNDS[0]+dx/2, g.BOUNDS[1], dx)
ys = np.arange(g.BOUNDS[2]+dx/2, g.BOUNDS[3], dx)
X, Y = np.meshgrid(xs, ys)
print(f'Evaluating {X.size} plan samples', flush=True)
f = g.features(X, Y)
base = -g.depth_from_features(f)
new = g.revised_from_features(f)
m = g.classify_from_features(f)
dam = g.damping_from_features(f)
vb = float(np.sum(np.maximum(-base,0)*f['inside'])*dx*dx)
vn = float(np.sum(np.maximum(-new,0)*m['initial_water'])*dx*dx)
counts=[]
for dp in [.08,.09,.10,.11,.12,.16,.18]:
    # Integrate exact vertical level counts at the plan quadrature points. This
    # is an estimate, not an exact count of a generated SPH lattice.
    levels = np.maximum(0.,np.floor(-new/dp+.5))*m['initial_water']
    count = int(round(np.sum(levels)*dx*dx/(dp*dp)))
    counts.append({'spacing_m':dp,'estimated_fluid_particles':count,
        'volume_over_dp_cubed':round(vn/dp**3),
        'estimated_three_bed_layer_particles':round(np.sum(m['domain'])*dx*dx/(dp*dp)*3),
        'note':f'{dx:g}m plan quadrature; excludes source chambers and vertical outer boundary layers'})
progress=np.linspace(0,1,11)
ob, db, sb=g.point_section(progress,np.zeros_like(progress),g.CFG)
on, dn, sn=g.point_section(progress,np.zeros_like(progress),g.REVISED_CFG)
sections=[{'shore_progress':float(p),'old_crest_offset_m':float(a),'new_crest_offset_m':float(b),
    'outward_extension_m':float(b-a),'ledge_depth_m':float(d)} for p,a,b,d in zip(progress,ob,on,dn)]
out={'interpretation':'Geometry only. All particle counts are estimates before native generation.',
    'quadrature_spacing_m':dx,'original_plan_area_m2':g.GEO['area_m2'],
    'quadrature_plan_area_m2':float(f['inside'].sum()*dx*dx),
    'baseline_water_volume_m3':vb,'revised_water_volume_m3':vn,'particle_estimates':counts,
    'nominal_reef_sections':sections,'metadata':g.metadata()}
np.savez_compressed(OUT/'geometry_grid_Reef2.npz',x=xs,y=ys,baseline_bed=base,revised_bed=new,
    domain=m['domain'],inside=f['inside'],water=m['initial_water'],damping=dam['weight'])
(OUT/'geometry_volume_Reef2.json').write_text(json.dumps(out,indent=2))
(OUT/'caisson_segments_Reef2.json').write_text(json.dumps(g.caisson_segments(),indent=2))
print(json.dumps({k:v for k,v in out.items() if k!='metadata'},indent=2),flush=True)

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axs=plt.subplots(1,3,figsize=(16,6),constrained_layout=True)
    for ax,z,title in zip(axs,[base,new,new-base],['Retained bed depth','Extended reef and sloped beach','Bed elevation change']):
        masked=np.where(m['domain'] if ax is axs[1] else f['inside'],z,np.nan)
        if ax is axs[2]:
            im=ax.pcolormesh(xs,ys,masked,cmap='RdBu_r',vmin=-1.5,vmax=1.5,shading='auto')
        else:
            im=ax.pcolormesh(xs,ys,-masked,cmap='viridis_r',vmin=-1.35,vmax=3.5,shading='auto')
        ax.plot(g.OUTLINE[:,0],g.OUTLINE[:,1],color='#303d4b',lw=.6)
        ax.plot(g.GENERATOR_ARC[:,0],g.GENERATOR_ARC[:,1],color='red',lw=2,label='37 source bays')
        ax.set_aspect('equal');ax.set_title(title);ax.set_xlabel('x east (m)');ax.set_ylabel('y north (m)')
        fig.colorbar(im,ax=ax,shrink=.65,label='m')
    fig.suptitle('wave_bending_with_tubing_waves Reef2 candidate: depth1.0 to0.8m, front1:4; geometry only')
    fig.savefig(OUT/'Geometry_Comparison_Reef2.png',dpi=150);plt.close(fig)
    sx=np.full(400,.62);sy=np.linspace(10,65,400);sf=g.features(sx,sy)
    fig,ax=plt.subplots(figsize=(12,4),constrained_layout=True)
    ax.plot(sy,np.where(sf['inside'],-g.depth_from_features(sf),np.nan),label='Retained bed')
    ax.plot(sy,np.where(g.classify_from_features(sf)['domain'],g.revised_from_features(sf),np.nan),label='New bed: reef outward + emerged 1:8 beach')
    ax.axhline(0,color='steelblue',ls='--',label='Still water');ax.set_ylim(-4,2)
    ax.set_xlabel('y north towards generator (m), x=0.62m');ax.set_ylabel('z up (m)')
    ax.legend();ax.grid(alpha=.2);ax.set_title('Nose section: no vertical peninsula wall')
    fig.savefig(OUT/'Nose_Section_Reef2.png',dpi=150);plt.close(fig)
except ModuleNotFoundError:
    print('Matplotlib unavailable; geometry data and audit remain complete.',flush=True)
