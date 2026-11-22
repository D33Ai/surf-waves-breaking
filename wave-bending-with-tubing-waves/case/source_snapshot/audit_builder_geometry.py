"""Read-only checks of authored builder geometry. Does not run a solver."""
from pathlib import Path
import json
import xml.etree.ElementTree as ET
import numpy as np
from scipy.spatial import cKDTree
import geometry as g
import chambers as ch
import build_wave_bending_with_tubing_waves as b

def coarser_damping(stride=4,buffer=1.):
    pts=g.PENINSULA
    tangent=np.gradient(pts,axis=0);tangent/=np.linalg.norm(tangent,axis=1)[:,None]
    normals=np.column_stack((-tangent[:,1],tangent[:,0]))
    progress=g.shore_progress(np.minimum(np.arange(len(pts)),len(pts)-2),np.where(np.arange(len(pts))==len(pts)-1,1.,0.))
    offsets=np.asarray(g.point_section(progress,pts[:,0],g.REVISED_CFG)[0])
    take=np.unique(np.r_[np.arange(0,len(pts),stride),len(pts)-1])
    reports=[]
    for i,j in zip(take[:-1],take[1:]):
        a,c=pts[i],pts[j];n=normals[i]+normals[j];n/=np.linalg.norm(n)
        mid=.5*(a+c);width=max(.25,min(10.,float(np.min(offsets[i:j+1]-14.)))-buffer)
        water1=a+normals[i]*width;water2=c+normals[j]*width
        land1=a-normals[i]*12.;land2=c-normals[j]*12.
        reports.append(dict(segment=[int(i),int(j)],limitmin=[*(mid+n*width),0],limitmax=[*mid,0],
            domain_xy=[p.tolist() for p in (water1,water2,land2,land1)],width_m=width,
            redumax_s_inverse=3.,factor_xyz=[1,1,.5]))
    return reports

def audit_damping(zones=None):
    if zones is None:zones=b.add_damping(ET.Element('special'))
    candidates=[];zone_ids=[]
    for k,z in enumerate(zones):
        q=np.array(z['domain_xy'])
        # Sample all quad sides and interiors, including exactly waterward edge.
        for s in np.linspace(0,1,9):
            a=q[0]*(1-s)+q[1]*s;d=q[3]*(1-s)+q[2]*s
            for t in np.linspace(0,1,33):
                candidates.append(a*(1-t)+d*t);zone_ids.append(k)
    p=np.array(candidates);f=g.features(p[:,0],p[:,1])
    O,_,_=g.point_section(f['progress'],p[:,0],g.REVISED_CFG)
    clear=O-f['pen']['d']; wet=f['inside']&(g.revised_from_features(f)<0)
    active=[]
    for j,z in enumerate(zones):
        ids=np.flatnonzero(np.array(zone_ids)==j)
        lo=np.array(z['limitmin'][:2]);hi=np.array(z['limitmax'][:2]);v=hi-lo
        a=(p[ids]-lo)@v/(v@v)
        active.extend(ids[a>1e-8])
    active=np.array(active);keep=active[wet[active]]
    i=keep[np.argmin(clear[keep])]
    # Count overlapping domains on an independent .2m grid near peninsula only.
    xx=np.arange(-70,80,.2);yy=np.arange(-35,36,.2);X,Y=np.meshgrid(xx,yy); pp=np.column_stack((X.ravel(),Y.ravel()))
    overlap=np.zeros(len(pp),int)
    for z in zones:
        q=np.array(z['domain_xy']);use=g.inside(pp[:,0],pp[:,1],q)
        lo=np.array(z['limitmin'][:2]);hi=np.array(z['limitmax'][:2]);v=hi-lo
        use &= ((pp-lo)@v)>1e-10
        overlap+=use
    samples=pp[overlap>1]; sample_counts=overlap[overlap>1]
    if len(samples):
        ff=g.features(samples[:,0],samples[:,1]); ww=ff['inside']&(g.revised_from_features(ff)<0)
        watermax=int(sample_counts[ww].max()) if ww.any() else 1
        watercount=int(ww.sum())
    else:watermax=1;watercount=0
    return {'zone_count':len(zones),'sampled_active_water_points':len(keep),
        'minimum_nominal_crest_clearance_m':float(clear[i]),'minimum_clearance_xy_m':p[i].tolist(),
        'minimum_clearance_segment':int(zone_ids[i]),'active_water_samples_below_14m_clearance':int(np.sum(clear[keep]<14-1e-6)),
        'quad_overlap_water_max_count':watermax,'overlap_water_grid_points_at_0p2m':watercount,
        'note':'Planes interpreted as zero at limitmin, growth toward limitmax; implementation must confirm native damping convention.'}

def audit_local_chamber_lattice(dp=.25):
    box=ch.bounds(dp); xx=np.arange(np.floor(box[0]/dp),np.ceil(box[1]/dp)+1)*dp
    yy=np.arange(np.floor(box[2]/dp),np.ceil(box[3]/dp)+1)*dp
    X,Y=np.meshgrid(xx,yy);p=np.column_stack((X.ravel(),Y.ravel()))
    cc=ch.classify(p[:,0],p[:,1],dp)
    use=(cc['chamber_id']>=0)&(cc['u']>-6.)&(cc['u']<-1.)
    pts=p[use];id=cc['chamber_id'][use]
    tree=cKDTree(pts);radius=2.6*dp
    pairs=np.array(list(tree.query_pairs(radius)))
    if len(pairs):
        pairs=pairs[id[pairs[:,0]]!=id[pairs[:,1]]]
    min_dist=float(np.min(np.linalg.norm(pts[pairs[:,0]]-pts[pairs[:,1]],axis=1))) if len(pairs) else None
    counts={}
    for i,j in pairs:
        key=f'{min(id[i],id[j])+1}-{max(id[i],id[j])+1}'
        counts[key]=counts.get(key,0)+1
    return {'dp_m':dp,'bounded_xy_grid_points':len(p),'interior_chamber_water_columns':len(pts),
        'cross_separator_fluid_pairs_inside_kernel_support':len(pairs),'kernel_support_m':radius,
        'minimum_pair_distance_m':min_dist,'pairs_by_bays':counts,
        'note':'Potential fluid coupling through thin separators, not measured leakage. Excludes common basin and chamber mouth.'}

def audit_floor():
    f=np.load(g.ROOT/'geometry_grid.npz');dx=float(f['x'][1]-f['x'][0]);gy,gx=np.gradient(f['revised_bed'],dx)
    slope=np.hypot(gx,gy);mask=f['water'].copy()
    for axis in (0,1):
        mask &= np.roll(f['water'],1,axis)&np.roll(f['water'],-1,axis)
    ratio=4/np.sqrt(1+slope*slope)
    return {'minimum_four_vertical_dp_normal_thickness_over_dp':float(ratio[mask].min()),
        'water_plan_fraction_with_four_vertical_dp_below_2p6dp_normal':float(np.mean(ratio[mask]<2.6)),
        'note':'Builder uses four vertical dp of solid floor; slope reduces physical normal support.'}

def audit_actual_grid(dp=.25):
    grid=b.prepare_grid(dp)
    counts={}
    for group in ['Fluid','Floor','Walls']+[f'Piston{i:02d}' for i in range(37)]:
        counts[group]=sum(int(mask.sum()) for z,mask in b.particle_masks(grid,dp,group))
    valid=grid['domain']&(grid['bed']<0)
    slopes=np.hypot(grid['gx'],grid['gy'])
    maxidx=np.flatnonzero(valid)[np.argmax(slopes[valid])]
    return {'dp_m':dp,'plan_columns':len(grid['x']),'shape':list(grid['shape']),
        'particle_counts':counts,'particle_count_total':sum(counts.values()),
        'maximum_actual_wet_floor_slope':float(slopes[maxidx]),
        'max_slope_xy_m':[float(grid['x'][maxidx]),float(grid['y'][maxidx])],
        'nominal_four_vertical_dp_minimum_normal_thickness_dp':float(4/np.sqrt(1+slopes[maxidx]**2)),
        'water_plan_fraction_below_2p6dp_normal_support':float(np.mean(4/np.sqrt(1+slopes[valid]**2)<2.6)),
        'initial_water_columns':int(valid.sum()),'initial_wet_column_depth_max_m':float(np.max(-grid['bed'][valid])),
        'scope':'Authored lattice counts before GenCase; does not write or launch a case.'}

if __name__=='__main__':
    coarse=[]
    for stride,buffer in [(4,1.),(5,1.),(6,1.),(4,.5)]:
        zones=coarser_damping(stride,buffer)
        rr={'stride':stride,'shoreward_buffer_m':buffer,**audit_damping(zones)}
        coarse.append(rr)
        if stride==4 and buffer==1.:
            (g.ROOT/'damping_zones_candidate_37.json').write_text(json.dumps(zones,indent=2))
    out={'damping':audit_damping(),'coarser_damping_candidates':coarse,'chamber_lattices':[audit_local_chamber_lattice(.25),audit_local_chamber_lattice(.10)],'floor':audit_floor()}
    (g.ROOT/'builder_geometry_audit.json').write_text(json.dumps(out,indent=2))
    print(json.dumps(out,indent=2),flush=True)
