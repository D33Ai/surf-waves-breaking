"""Inspect native reported topology exceptions; preserve them without repair."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import json
from pathlib import Path
import numpy as np

ROOT=Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002')
SURFACE=ROOT/'viewer/production_reef2aim/review/surface'
OUT=Path('/mnt/c/Users/moore/Documents/Codex/2026-10-02/ok/work/wave_bending_with_tubing_waves_next/repair_small_edge_audit.json')

def main():
    os.nice(12)
    manifest=json.loads((SURFACE/'manifest.json').read_text());rows=[]
    for frame in manifest['frames']:
        if not frame.get('available') or frame.get('conversion_pipeline')!='native-isosurface-aligned-two-tiles-exact-merge-v3' or frame.get('open_or_nonmanifold_edges',0)==0:continue
        v=np.memmap(SURFACE/frame['vertex_file'],'<f4','r',shape=(frame['vertex_count'],7))
        tri=np.memmap(SURFACE/frame['index_file'],'<u4','r',shape=(frame['index_count']//3,3))
        try:
            keys=np.empty(len(tri)*3,np.uint64)
            for j,(a,b) in enumerate([(0,1),(1,2),(2,0)]):
                lo=np.minimum(tri[:,a],tri[:,b]).astype(np.uint64);hi=np.maximum(tri[:,a],tri[:,b]).astype(np.uint64)
                keys[j*len(tri):(j+1)*len(tri)]=(lo<<32)|hi
            unique,counts=np.unique(keys,return_counts=True);bad=counts!=2;edge=unique[bad]
            a=(edge>>32).astype(np.uint32);b=(edge&0xffffffff).astype(np.uint32)
            xyz1=np.asarray(v[a,:3]);xyz2=np.asarray(v[b,:3]);lengths=np.linalg.norm(xyz1-xyz2,axis=1)
            row=dict(part=frame['part'],time_s=frame['time_s'],recorded_count=frame['open_or_nonmanifold_edges'],
                independent_count=len(edge),boundary_edge_count=int((counts==1).sum()),nonmanifold_edge_count=int((counts>2).sum()),
                edge_incidence=counts[bad].tolist(),lengths_m=lengths.tolist(),endpoint_a=xyz1.tolist(),endpoint_b=xyz2.tolist())
            rows.append(row);print(json.dumps({'topology_exception_part':frame['part'],'count':len(edge),'max_length_m':float(lengths.max())}),flush=True)
            del keys,lo,hi,unique,counts,edge
        finally:v._mmap.close();tri._mmap.close()
    result=dict(method='Independent full undirected edge incidence for every repaired frame flagged by reconstruction metadata. No native features removed, smoothed or filled.',
        frames_checked=rows,metadata_flagged_frames=len(rows),boundary_edges=sum(f['boundary_edge_count'] for f in rows),
        nonmanifold_edges=sum(f['nonmanifold_edge_count'] for f in rows),
        maximum_exception_edge_m=max((max(f['lengths_m']) for f in rows),default=0),
        limitation='Microscopic native marching-cell nonmanifold features are retained. The full sequence is not claimed to be everywhere manifold; all x=0 seams independently pass.')
    tmp=OUT.with_suffix('.json.tmp');tmp.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');os.replace(tmp,OUT)

if __name__=='__main__':main()
