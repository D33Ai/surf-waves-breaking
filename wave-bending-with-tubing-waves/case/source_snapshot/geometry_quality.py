from pathlib import Path
import json
import numpy as np
import geometry as g

r=g.ROOT
a=json.loads((r/'js_baseline_verification.json').read_text())
ff=g.features([q['x'] for q in a],[q['y'] for q in a])
err=float(np.max(np.abs(g.depth_from_features(ff)-[q['depth'] for q in a])))
grid=np.load(r/'geometry_grid.npz')
new=grid['revised_bed']; old=grid['baseline_bed']; dx=float(grid['x'][1]-grid['x'][0])
inside=grid['water']; clean=inside.copy()
for axis in (0,1):
    clean &= np.roll(inside,1,axis)&np.roll(inside,-1,axis)
grad=np.gradient(new,dx);sl=np.hypot(*grad)
idx=np.unravel_index(np.argmax(np.where(clean,sl,-np.inf)),sl.shape)
seg=g.caisson_segments()
front=np.array([seg[0]['start']]+[s['end'] for s in seg])
normal=np.array([s['inward_normal'] for s in seg]);endn=np.vstack((normal[0],normal[:-1]+normal[1:],normal[-1]))
endn/=np.linalg.norm(endn,axis=1)[:,None]
L=5.5; back=front-L*endn
quads=np.array([[front[i],front[i+1],back[i+1],back[i]] for i in range(len(seg))])
area=np.abs(np.sum(quads[:,:,0]*np.roll(quads[:,:,1],-1,axis=1)-quads[:,:,1]*np.roll(quads[:,:,0],-1,axis=1),axis=1))/2
def cross(u,v):return u[0]*v[1]-u[1]*v[0]
def proper_cross(a,b,c,d):
    return cross(b-a,c-a)*cross(b-a,d-a)<-1e-12 and cross(d-c,a-c)*cross(d-c,b-c)<-1e-12
edges=[(front[i],back[i]) for i in range(len(front))]
crossings=[(i,j) for i in range(len(edges)) for j in range(i+1,len(edges)) if proper_cross(*edges[i],*edges[j])]
rows=[]
# At each nominal offset curve sample record truncation by generation apron.
for i in range(548,1120,8):
    p=g.OUTLINE[i]; tangent=g.OUTLINE[i+2]-g.OUTLINE[i-2]; tangent/=np.linalg.norm(tangent)
    normalp=np.array([-tangent[1],tangent[0]])
    progress=g.shore_progress(g.near(p[0],p[1],g.PENINSULA)['i'],g.near(p[0],p[1],g.PENINSULA)['t'])
    off,depth,slope=g.point_section(progress,p[0],g.REVISED_CFG)
    xy=p+normalp*off; f=g.features(xy[0],xy[1])
    rows.append({'outline_index':i,'progress':float(progress),'nominal_crest_xy_m':xy.tolist(),
        'inside':bool(f['inside']),'source_arc_distance_m':float(f['gen']['d']),
        'nominal_depth_m':float(depth),'actual_depth_m':float(-g.revised_from_features(f)),
        'nominal_reef_offset_m':float(off)})
report={'baseline_JS_equivalence':{'samples':len(a),'max_depth_error_m':err,'passed':err<1e-10},
    'sampled_bed_slope':{'grid_spacing_m':dx,'interior_water_percentiles':dict(zip(['50','90','99','100'],np.percentile(sl[clean],[50,90,99,100]).tolist())),
        'max_xy_m':[float(grid['x'][idx[1]]),float(grid['y'][idx[0]])],
        'interpretation':'Includes retained outer-edge return swales and generator apron; slope alone is not a stability result'},
    'nominal_reef_crest_samples':rows,
    'recessed_chamber_concept':{'length_m':L,'total_plan_area_m2':float(area.sum()),
        'approx_water_volume_m3':float(area.sum()*g.CFG['deep']),
        'front_width_m_range':np.ptp(front,axis=0).tolist(),
        'aperture_length_range_m':[float(np.min(np.linalg.norm(np.diff(front,axis=0),axis=1))),float(np.max(np.linalg.norm(np.diff(front,axis=0),axis=1)))],
        'back_width_range_m':[float(np.min(np.linalg.norm(np.diff(back,axis=0),axis=1))),float(np.max(np.linalg.norm(np.diff(back,axis=0),axis=1)))],
        'separator_ray_crossings':crossings,'quads_xy_m':quads.tolist(),
        'warning':'Concept only: translating piston-separator overlap and all wetted gaps still need particle-generation verification.'}}
(r/'geometry_quality.json').write_text(json.dumps(report,indent=2))
print(json.dumps({k:v for k,v in report.items() if k!='nominal_reef_crest_samples' and k!='recessed_chamber_concept'},indent=2))
print('Chambers',json.dumps({k:v for k,v in report['recessed_chamber_concept'].items() if k!='quads_xy_m'},indent=2))
print('Crest nominal curve outside count',sum(not q['inside'] for q in rows),'of',len(rows))
print('Crest caisson arc distance min',min(q['source_arc_distance_m'] for q in rows))
print('Crest actual/nominal mismatch max',max(abs(q['actual_depth_m']-q['nominal_depth_m']) for q in rows))
