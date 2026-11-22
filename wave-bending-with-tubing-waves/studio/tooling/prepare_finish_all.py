from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import json,time,hashlib
from prepare_barrel_finish import ROOT,STUDIO,SOURCE,OUT,clean_normals,publish,broad_anchors,lip_anchors

meta=json.loads((SOURCE/'case.json').read_text());states=json.loads((SOURCE/'review/manifest.json').read_text())['frames']
def process(f):
    s=f['surface'];v=np.fromfile(SOURCE/'review'/s['vertex_file'],'<f4').reshape(-1,7);indices=np.fromfile(SOURCE/'review'/s['index_file'],'<u4')
    assert len(v)==s['vertex_count'] and len(indices)==s['index_count'] and np.isfinite(v).all() and indices.max()<len(v)
    sha={'positions':hashlib.sha256(v[:,:3].copy().tobytes()).hexdigest(),'indices':hashlib.sha256(indices.tobytes()).hexdigest(),'vertex_file':hashlib.sha256(v.tobytes()).hexdigest()}
    anchors=lip_anchors(v,indices,broad_anchors(v,meta));points={}
    for side in ['left','right']:
        a=anchors[side];point=a['point'].copy();near=((v[:,0]-point[0])**2+(v[:,1]-point[1])**2<36)&(v[:,2]>=.45)&(v[:,5]<-.25)
        samples=v[near,:3]
        if a['kind']=='connected-underside' and len(samples)>=64:
            outward=samples[:,0]*(1 if side=='left' else -1);samples=samples[outward>=np.percentile(outward,60)]
            lo,hi=np.percentile(samples[:,1],[20,65]);q=samples[(samples[:,1]>=lo)&(samples[:,1]<=hi)]
            if len(q):point=q.mean(axis=0)
        points[side]={'point':point.tolist(),'kind':a['kind']}
    grid=np.full((234,405),-100,np.float32)
    ix=np.floor((v[:,0]+100.8)/.5).astype(np.int32);iy=np.floor((v[:,1]+43.2)/.5).astype(np.int32)
    keep=(ix>=0)&(ix<405)&(iy>=0)&(iy<234)
    np.maximum.at(grid,(iy[keep],ix[keep]),v[keep,2])
    normals,stats=clean_normals(v,indices);assert np.isfinite(normals).all()
    name=f"normal_{f['part']:04d}.bin";tmp=OUT/(name+'.tmp');normals.tofile(tmp);tmp.replace(OUT/name)
    rec={'vertex_count':len(v),'bytes':normals.nbytes,'file':name,'normal_sha256':hashlib.sha256(normals.tobytes()).hexdigest(),'source_sha256':sha,**stats}
    return f,rec,points,grid

records={};tracks={};smooth={};start=time.time()
with ThreadPoolExecutor(max_workers=2) as pool:
    for f,rec,points,grid in pool.map(process,states):
        targets={};eye_heights={'face':{},'elevated':{}}
        for side in ['left','right']:
            p=points[side]['point'];raw=np.array([p[0],np.clip(p[2]-.2,.35,1.05),-p[1]+.35])
            if side in smooth:
                delta=raw-smooth[side];raw=smooth[side]+delta*min(.32,.8/max(np.linalg.norm(delta),.001))
            smooth[side]=raw;targets[side]=raw.tolist()
            for angle,distance,base in [('face',11,1.15),('elevated',14,2.2)]:
                az=(.75 if side=='left' else -.75)+(0 if angle=='face' else .50 if side=='left' else -.50)
                el=np.arcsin(np.clip((base-raw[1])/distance,-.5,.5));e=raw+np.array([distance*np.sin(az)*np.cos(el),base-raw[1],distance*np.cos(az)*np.cos(el)])
                ix=int(np.floor((e[0]+100.8)/.5));iy=int(np.floor((-e[2]+43.2)/.5));top=-100
                if 0<=ix<405 and 0<=iy<234:top=float(grid[max(0,iy-1):min(234,iy+2),max(0,ix-1):min(405,ix+2)].max())
                eye_heights[angle][side]=max(base,top+.22)
        records[str(f['part'])]=rec;tracks[str(f['part'])]={'time_s':f['time_s'],'native_aim_points':points,'graphics_targets':targets,'eye_heights':eye_heights}
        if f['part']%10==0:
            status={'status':'processing','states':len(records),'target_states':201,'elapsed_s':round(time.time()-start,1),'workers':2}
            publish(ROOT/'work/barrel_finish_progress.json',status);print(json.dumps(status),flush=True)
manifest={'status':'ready','kind':'cosmetic_shading_normals','native_geometry_modified':False,'normal_format':'float16 x 3','edge_cutoff_m':.26,'feature_angle_deg':35,'maximum_normal_adjustment_deg':15,'iterations':2,'frames':records}
publish(OUT/'manifest.json',manifest);publish(OUT/'camera_tracks.json',{'kind':'camera_only','source_water_modified':False,'frames':tracks,'note':'Outboard underside samples guide the camera. Camera eye heights are raised when needed to clear the native surface. These are appearance cues, not validated barrel or surfer trajectories.'})
publish(ROOT/'outputs/WB01_Barrel_Finish_Record.json',manifest)
publish(ROOT/'work/barrel_finish_progress.json',{'status':'ready','states':201,'elapsed_s':round(time.time()-start,1),'workers':2})
print(json.dumps({'status':'ready','states':201,'elapsed_s':round(time.time()-start,1)}),flush=True)
