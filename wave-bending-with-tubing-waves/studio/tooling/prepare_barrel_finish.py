from pathlib import Path
import os,json,time,hashlib,argparse
os.environ['OMP_NUM_THREADS']='3'
import numpy as np
from scipy.sparse import coo_matrix
from render_films import ROOT,STUDIO,SOURCE,broad_anchors,lip_anchors

OUT=STUDIO/'finish';OUT.mkdir(exist_ok=True)
def publish(p,data):
    t=p.with_suffix('.tmp');t.write_text(json.dumps(data,indent=2),encoding='utf-8');t.replace(p)
def clean_normals(v,indices):
    p=v[:,:3];n=v[:,3:6].copy();n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-8)
    tri=indices.reshape(-1,3)
    row=np.concatenate([tri[:,0],tri[:,1],tri[:,2]]);col=np.concatenate([tri[:,1],tri[:,2],tri[:,0]])
    d2=np.einsum('ij,ij->i',p[row]-p[col],p[row]-p[col]);alignment=np.einsum('ij,ij->i',n[row],n[col])
    keep=(d2<.26**2)&(alignment>np.cos(np.deg2rad(35)))
    row=row[keep];col=col[keep];w=np.exp(-d2[keep]/.18**2).astype(np.float32)
    matrix=coo_matrix((np.concatenate([w,w]),(np.concatenate([row,col]),np.concatenate([col,row]))),shape=(len(v),len(v))).tocsr()
    denom=np.asarray(matrix.sum(axis=1)).ravel();out=n.copy()
    for _ in range(2):
        avg=matrix.dot(out)/np.maximum(denom[:,None],1e-8)
        avg=np.where((denom>1e-8)[:,None],avg,out)
        out=n*.22+avg*.78;out/=np.maximum(np.linalg.norm(out,axis=1,keepdims=True),1e-8)
    theta=np.arccos(np.clip(np.einsum('ij,ij->i',n,out),-1,1));t=np.minimum(1,np.deg2rad(15)/np.maximum(theta,1e-8))
    denom=np.maximum(np.sin(theta),1e-8)
    limited=(np.sin((1-t)*theta)/denom)[:,None]*n+(np.sin(t*theta)/denom)[:,None]*out
    out=np.where((theta<1e-5)[:,None],n,limited);out/=np.maximum(np.linalg.norm(out,axis=1,keepdims=True),1e-8)
    angles=np.degrees(np.arccos(np.clip(np.einsum('ij,ij->i',n,out),-1,1)))
    return out.astype('<f2'),{'median_normal_change_deg':float(np.median(angles)),'p95_normal_change_deg':float(np.percentile(angles,95)),'max_normal_change_deg':float(angles.max())}
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--pilot',action='store_true');args=ap.parse_args()
    catalog=json.loads((SOURCE/'review/manifest.json').read_text());meta=json.loads((SOURCE/'case.json').read_text());states=catalog['frames']
    picked=[85,110,125,145,158] if args.pilot else list(range(201));records={};tracks={};smooth={};start=time.time()
    for f in states:
        if f['part'] not in picked:continue
        s=f['surface'];vp=SOURCE/'review'/s['vertex_file'];ip=SOURCE/'review'/s['index_file']
        v=np.fromfile(vp,'<f4').reshape(-1,7);indices=np.fromfile(ip,'<u4');assert len(v)==s['vertex_count'] and len(indices)==s['index_count'] and np.isfinite(v).all() and indices.max()<len(v)
        source_sha={'positions':hashlib.sha256(v[:,:3].copy().tobytes()).hexdigest(),'indices':hashlib.sha256(indices.tobytes()).hexdigest(),'vertex_file':hashlib.sha256(v.tobytes()).hexdigest()}
        anchors=lip_anchors(v,indices,broad_anchors(v,meta));points={};camera_points={}
        for side in ['left','right']:
            a=anchors[side];point=a['point'].copy();near=((v[:,0]-point[0])**2+(v[:,1]-point[1])**2<36)&(v[:,2]>=.45)&(v[:,5]<-.25)
            samples=v[near,:3]
            if a['kind']=='connected-underside' and len(samples)>=64:
                outward=samples[:,0]*(1 if side=='left' else -1)
                samples=samples[outward>=np.percentile(outward,60)]
                lo,hi=np.percentile(samples[:,1],[20,65]);q=samples[(samples[:,1]>=lo)&(samples[:,1]<=hi)]
                if len(q):point=q.mean(axis=0)
            points[side]={'point':point.tolist(),'kind':a['kind']}
            raw=np.array([point[0],np.clip(point[2]-.2,.35,1.05),-point[1]+.35])
            if side in smooth and not args.pilot:
                delta=raw-smooth[side];raw=smooth[side]+delta*min(.32,.8/max(np.linalg.norm(delta),.001))
            smooth[side]=raw;camera_points[side]=raw.tolist()
        tracks[str(f['part'])]={'time_s':f['time_s'],'native_aim_points':points,'graphics_targets':camera_points}
        normals,stats=clean_normals(v,indices);name=f"normal_{f['part']:04d}.bin";normals.tofile(OUT/name)
        records[str(f['part'])]={'vertex_count':len(v),'bytes':normals.nbytes,'file':name,'normal_sha256':hashlib.sha256(normals.tobytes()).hexdigest(),'source_sha256':source_sha,**stats}
        manifest={'status':'pilot' if args.pilot else 'processing','kind':'cosmetic_shading_normals','native_geometry_modified':False,'normal_format':'float16 x 3','edge_cutoff_m':.26,'feature_angle_deg':35,'maximum_normal_adjustment_deg':15,'iterations':2,'frames':records}
        if f['part']%10==0 or args.pilot:
            publish(ROOT/'work/barrel_finish_progress.json',{'status':'processing','processed_states':len(records),'target_states':len(picked),'elapsed_s':round(time.time()-start,1)})
            print(json.dumps({'part':f['part'],'processed':len(records),'elapsed_s':round(time.time()-start,1),**stats}),flush=True)
        del v,indices,normals
    manifest['status']='pilot' if args.pilot else 'ready';publish(OUT/'manifest.json',manifest)
    publish(OUT/'camera_tracks.json',{'kind':'camera_only','source_water_modified':False,'frames':tracks,'note':'Connected underside samples guide the camera. These are appearance cues, not validated barrel or surfer trajectories.'})
    publish(ROOT/'outputs/WB01_Barrel_Finish_Record.json',manifest)
    print(json.dumps({'status':manifest['status'],'states':len(records),'elapsed_s':round(time.time()-start,1)}),flush=True)
if __name__=='__main__':main()
