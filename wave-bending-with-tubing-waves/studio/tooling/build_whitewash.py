from pathlib import Path
import argparse, json, time, hashlib
import numpy as np
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter, shift, maximum_filter

SOURCE=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002/viewer/production_reef2aim')
OUTPUT=Path('/mnt/c/Users/moore/Documents/Codex/2026-10-11/https-chatgpt-com-share-6acc32b3-44bc/outputs/WB01_Cinematic_Studio/effects')
BOUNDS=(-100.8,-43.2,100.8,73.2)
CELL=.4
WIDTH=504
HEIGHT=291

def contact_seeds(v):
    underside=(v[:,5]<-.30)&(v[:,2]>-.05)&(v[:,2]<.85)&(v[:,6]>1.2)&(np.abs(v[:,0])<94)&(v[:,1]<60)
    u=np.asarray(v[underside,:3]); speed=np.asarray(v[underside,6])
    field=np.zeros((HEIGHT,WIDTH),np.float32)
    if len(u)<32:return field,{'underside_vertices':len(u),'contact_vertices':0}
    upper=(v[:,5]>.40)&(v[:,2]>-.25)&(v[:,2]<.8)&(v[:,0]>u[:,0].min()-.3)&(v[:,0]<u[:,0].max()+.3)&(v[:,1]>u[:,1].min()-.3)&(v[:,1]<u[:,1].max()+.3)
    p=np.asarray(v[upper,:3]);
    if not len(p):return field,{'underside_vertices':len(u),'contact_vertices':0}
    distance,ids=cKDTree(p).query(u,k=min(12,len(p)),distance_upper_bound=.30,workers=2)
    if ids.ndim==1:ids=ids[:,None];distance=distance[:,None]
    valid=ids<len(p); neighbours=p[np.minimum(ids,len(p)-1)]
    gap=u[:,None,2]-neighbours[:,:,2]
    xy=np.linalg.norm(u[:,None,:2]-neighbours[:,:,:2],axis=2)
    touching=valid&(gap>.065)&(gap<.20)&(xy<.24)&(distance<.30)
    hit=touching.any(axis=1); q=u[hit]; s=speed[hit]
    if len(q):
        x=np.floor((q[:,0]-BOUNDS[0])/CELL).astype(int); y=np.floor((q[:,1]-BOUNDS[1])/CELL).astype(int)
        inside=(x>=0)&(x<WIDTH)&(y>=0)&(y<HEIGHT); x=x[inside];y=y[inside];s=s[inside]
        count=np.zeros_like(field); strength=np.zeros_like(field)
        np.add.at(count,(y,x),1);np.add.at(strength,(y,x),np.clip((s-1.2)/3.0,.3,1.0))
        neighbourhood=maximum_filter(count,size=3)
        strength[neighbourhood<3]=0
        field=gaussian_filter(np.clip(strength/5,0,1),1.1)*1.8
        field=np.clip(field,0,1)
    return field,{'underside_vertices':len(u),'contact_vertices':int(hit.sum()),'seed_cells':int((field>.1).sum())}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--pilot',action='store_true');args=ap.parse_args()
    catalog=json.loads((SOURCE/'review/manifest.json').read_text());frames=catalog['frames']
    if args.pilot:frames=[f for f in frames if f['part'] in [0,75,100,120,150,180,200]]
    OUTPUT.mkdir(exist_ok=True); history=np.zeros((HEIGHT,WIDTH),np.float32); last=0.; records=[];started=time.time()
    for f in frames:
        s=f['surface'];v=np.memmap(SOURCE/'review'/s['vertex_file'],dtype='<f4',mode='r',shape=(s['vertex_count'],7))
        seeds,stats=contact_seeds(v);dt=max(0,f['time_s']-last)
        if args.pilot:history=seeds
        else:
            history=shift(history,(-1.5*dt/CELL,0),order=1,mode='constant',prefilter=False)*np.exp(-dt/2.4)
            history=np.maximum(history,seeds)
        data=np.round(np.clip(history,0,1)*255).astype(np.uint8)
        name=f"whitewash_{f['part']:04d}.bin"
        if not args.pilot:(OUTPUT/name).write_bytes(data.tobytes())
        rec={'part':f['part'],'time_s':f['time_s'],**stats,'whitewash_cells':int((data>25).sum()),'sha256':hashlib.sha256(data.tobytes()).hexdigest(),'file':name}
        records.append(rec);last=f['time_s'];del v
        if args.pilot or f['part']%20==0:print(json.dumps({'completed':len(records),'total':len(frames),'elapsed_s':round(time.time()-started,1),**rec}),flush=True)
    report={'status':'pilot' if args.pilot else 'ready','width':WIDTH,'height':HEIGHT,'cell_m':CELL,'bounds':list(BOUNDS),'texture_bytes':WIDTH*HEIGHT,'frames':records,'description':'Cosmetic whitewash seeded by proximity of fast overturned underside surface to a lower upward-facing surface. Saved positions, normals and speed are read without modification. Seeds persist with a 2.4-second visual decay and 1.5 m/s shoreward visual drift. This is an appearance mask, not a simulated air/foam field.','criteria':{'underside_normal_z_below':-.30,'underside_height_m':[-.05,.85],'minimum_speed_m_s':1.2,'lower_surface_gap_m':[.065,.20],'horizontal_proximity_m':.24,'native_spacing_m':.1},'native_geometry_changed':False,'elapsed_s':round(time.time()-started,1)}
    (OUTPUT/('pilot.json' if args.pilot else 'manifest.json')).write_text(json.dumps(report,indent=2))

if __name__=='__main__':main()
