"""Independent, bounded validation of the saved wave_bending_with_tubing_waves surface repair.

Reads source/viewer files only. Writes this validator's report outside the viewer.
Each invocation is bounded; --watch polls at <=20 second intervals for a finalizer.
"""
import os
os.environ['OPENBLAS_NUM_THREADS'] = '1'
os.environ['OMP_NUM_THREADS'] = '1'
from pathlib import Path
import argparse, csv, datetime, hashlib, json, math, time
import numpy as np

PROJECT = Path('/home/user/SlabLabRuns/wave_bending_with_tubing_waves_SPH_BeachR1_20261002')
VIEWER = PROJECT/'viewer/production_reef2aim'
REPAIR = PROJECT/'surface_repair_20261003'
SURFACE = VIEWER/'review/surface'
PARTICLES = VIEWER/'review/particles'
RUN = PROJECT/'runs/production_dp100_reef2aim'
OUTPUT = Path('/mnt/c/Users/moore/Documents/Codex/2026-10-02/ok/outputs/wave_bending_with_tubing_waves_Beach_R1/Surface_Repair_Validation.json')
CACHE = Path('/mnt/c/Users/moore/Documents/Codex/2026-10-02/ok/work/wave_bending_with_tubing_waves_next/surface_repair_validation_progress.json')
PIPELINE = 'native-isosurface-aligned-two-tiles-exact-merge-v3'
BOUNDS = [[-100.8,-43.2,-4.2,0.,73.2,8.04],[0.,-43.2,-4.2,100.8,73.2,8.04]]
ORIGIN = np.array([-112., -56.])
NX, NY = 226, 138


def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def atomic(path, value):
    tmp = path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False)+'\n')
    os.replace(tmp, path)


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for data in iter(lambda:f.read(8*1024**2), b''):
            digest.update(data)
    return digest.hexdigest()


def signature(frame):
    return [frame['vertex_sha256'], frame['index_sha256'], frame['vertex_count'],
            frame['index_count'], frame.get('conversion_pipeline')]


def xy_codes(points):
    ij = np.floor(points[:,:2]-ORIGIN).astype(np.int32)
    if np.any(ij < 0) or np.any(ij[:,0] >= NX) or np.any(ij[:,1] >= NY):
        raise ValueError('Points outside declared validation grid')
    return ij[:,1]*NX+ij[:,0]


def validate_frame(frame, original):
    n, ni = frame['vertex_count'], frame['index_count']
    if ni % 3 or frame['triangle_count']*3 != ni:
        raise ValueError('Inconsistent triangle count')
    if frame['source_water_particles'] != original['source_water_particles'] or frame['fluid_particles'] != original['fluid_particles']:
        raise ValueError('Source water counts changed during repair')
    if frame['time_s'] != original['time_s'] or frame['part'] != original['part']:
        raise ValueError('Source time/part changed during repair')
    if frame.get('tile_seam_boundary_points') != 0 or frame.get('tile_bounds') != BOUNDS:
        raise ValueError('Tile seam metadata/bounds invalid')
    tiles = frame.get('native_tiles', [])
    if len(tiles) != 2:
        raise ValueError('Expected two native tile provenance records')
    for j, tile in enumerate(tiles):
        cmd = tile['command']
        required = [f'-first:{frame["part"]}',f'-last:{frame["part"]}', '-onlytype:+fluid,-bound', '-distnode:0.12', '-vars:vel']
        if not all(v in cmd for v in required) or any(v.startswith('-onlypos') for v in cmd):
            raise ValueError('Tile provenance does not retain all native fluid input')
        bounds = next(v for v in cmd if v.startswith('-iso_limits:')).split(':')[1:]
        if list(map(float,bounds)) != BOUNDS[j] or str(RUN/'data') not in cmd:
            raise ValueError('Unexpected reconstruction bounds/source')
    hashes = {}
    for key, expected_size in [('vertex',n*28),('index',ni*4)]:
        path = SURFACE/frame[key+'_file']
        if path.stat().st_size != expected_size:
            raise ValueError(f'{key} byte length mismatch')
        hashes[key] = sha(path)
        if hashes[key] != frame[key+'_sha256']:
            raise ValueError(f'{key} SHA256 mismatch')
    vertices = np.memmap(SURFACE/frame['vertex_file'], '<f4', 'r', shape=(n,7))
    indices = np.memmap(SURFACE/frame['index_file'], '<u4', 'r', shape=(ni//3,3))
    lower, upper = np.full(3,np.inf), np.full(3,-np.inf)
    normal_min, normal_max, maxedge = np.inf, 0., 0.
    seamkeys = []
    try:
        for start in range(0,n,250000):
            data = vertices[start:start+250000]
            if not np.isfinite(data).all():
                raise ValueError('Nonfinite surface attribute')
            lower = np.minimum(lower,data[:,:3].min(0)); upper = np.maximum(upper,data[:,:3].max(0))
            lengths = np.linalg.norm(data[:,3:6],axis=1)
            normal_min = min(normal_min,float(lengths.min())); normal_max = max(normal_max,float(lengths.max()))
        if normal_min < .999 or normal_max > 1.001:
            raise ValueError('Surface normals not normalized')
        for start in range(0,len(indices),100000):
            ids = indices[start:start+100000]
            if ids.max() >= n:
                raise ValueError('Out-of-range surface index')
            xyz = vertices[ids,:3]
            for a,b in [(0,1),(1,2),(2,0)]:
                edge = np.linalg.norm(xyz[:,a]-xyz[:,b],axis=1)
                maxedge = max(maxedge,float(edge.max()))
                on = (np.abs(xyz[:,a,0]) < 1e-5)&(np.abs(xyz[:,b,0]) < 1e-5)
                if on.any():
                    lo = np.minimum(ids[on,a],ids[on,b]).astype(np.uint64)
                    hi = np.maximum(ids[on,a],ids[on,b]).astype(np.uint64)
                    seamkeys.append((lo<<32)|hi)
        if maxedge > math.sqrt(3)*.12+1e-4:
            raise ValueError('Triangle extends beyond one native reconstruction cell')
        keys, incidence = np.unique(np.concatenate(seamkeys),return_counts=True) if seamkeys else (np.array([],dtype=np.uint64),np.array([],dtype=np.int64))
        boundary, nonmanifold = int((incidence==1).sum()), int((incidence>2).sum())
        if boundary or nonmanifold:
            raise ValueError('Independent x=0 seam edge incidence failed')
        declared = frame['bounds']
        expected = np.array([declared[k] for k in ['xmin','ymin','zmin','xmax','ymax','zmax']])
        if not np.allclose(np.r_[lower,upper],expected,rtol=0,atol=1e-5):
            raise ValueError('Surface bounds disagree with catalog')
    finally:
        vertices._mmap.close(); indices._mmap.close()
    return dict(part=frame['part'],time_s=frame['time_s'],signature=signature(frame),pass_validation=True,
        source_water_particles=frame['source_water_particles'],vertex_count=n,index_count=ni,
        vertex_sha256=hashes['vertex'],index_sha256=hashes['index'],
        maximum_triangle_edge_m=maxedge,finite_attributes=True,index_bounds_valid=True,
        normal_length_range=[normal_min,normal_max],independent_seam_edges=len(keys),
        independent_seam_boundary_edges=boundary,independent_seam_nonmanifold_edges=nonmanifold,
        recorded_open_or_nonmanifold_edges=frame['open_or_nonmanifold_edges'],
        tile_provenance_checked=True,validated_utc=stamp())


def validate_particle_coverage(pframe, sframe):
    path = PARTICLES/pframe['file']
    if path.stat().st_size != pframe['point_count']*24:
        raise ValueError('Particle derivative size mismatch')
    data = np.memmap(path,'<f4','r',shape=(pframe['point_count'],6))
    counts=np.zeros(NX*NY,np.int64);tops=np.full(NX*NY,-np.inf);bottoms=np.full(NX*NY,np.inf)
    total=0;volume=0.;digest=hashlib.sha256()
    try:
        for first in range(0,len(data),250000):
            chunk=data[first:first+250000]
            digest.update(memoryview(chunk).cast('B'))
            if not np.isfinite(chunk).all():
                raise ValueError('Nonfinite native-derived record')
            f=chunk[chunk[:,5]==0];total+=len(f)
            if not len(f):continue
            code=xy_codes(f);counts+=np.bincount(code,minlength=NX*NY)
            np.maximum.at(tops,code,f[:,2]);np.minimum.at(bottoms,code,f[:,2])
            if np.any(f[:,4]<=0):raise ValueError('Nonpositive fluid density')
            volume+=float(np.sum(1./f[:,4],dtype=np.float64))
    finally:data._mmap.close()
    if digest.hexdigest()!=pframe['sha256'] or total!=pframe['fluid_particles'] or total!=sframe['source_water_particles']:
        raise ValueError('Source particle hash/count mismatch')
    vertices=np.memmap(SURFACE/sframe['vertex_file'],'<f4','r',shape=(sframe['vertex_count'],7))
    scount=np.zeros(NX*NY,np.int64)
    try:
        for start in range(0,len(vertices),250000):
            scount+=np.bincount(xy_codes(vertices[start:start+250000]),minlength=NX*NY)
    finally:vertices._mmap.close()
    bulk=(counts>=100)&(tops-bottoms>=.3)
    missing=np.flatnonzero(bulk&(scount==0))
    xx=np.arange(NX*NY)%NX+ORIGIN[0];yy=np.arange(NX*NY)//NX+ORIGIN[1]
    northeast=bulk&(xx>=40)&(xx<60)&(yy>=25)&(yy<55)
    return dict(part=pframe['part'],time_s=pframe['time_s'],surface_signature=signature(sframe),
        source_records_scanned=pframe['point_count'],fluid_records_scanned=total,
        particle_sha256=digest.hexdigest(),particle_manifest_hash_matches=True,
        bulk_water_columns=int(bulk.sum()),bulk_columns_without_surface=len(missing),
        former_hole_bulk_columns=int(northeast.sum()),former_hole_columns_without_surface=int((northeast&(scount==0)).sum()),
        missing_columns=[dict(x_m=float(xx[i]),y_m=float(yy[i]),fluid_records=int(counts[i])) for i in missing],
        particle_mass_over_density_volume_m3=volume,reconstructed_volume_m3=sframe['enclosed_mesh_volume_m3'],
        volume_relative_difference=(sframe['enclosed_mesh_volume_m3']-volume)/volume,
        pass_validation=len(missing)==0,validated_utc=stamp())


def raw_fingerprints():
    return [dict(name=f.name,bytes=f.stat().st_size,mtime_ns=f.stat().st_mtime_ns) for f in sorted((RUN/'data').glob('Part_????.bi4'))]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--watch',action='store_true');parser.add_argument('--max-seconds',type=float,default=1200)
    args=parser.parse_args();os.nice(12)
    if hasattr(os,'sched_getaffinity'):
        allowed=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,allowed[-1:])
    started=time.monotonic();original=json.loads((REPAIR/'original_surface_manifest.json').read_text());orig={f['part']:f for f in original['frames']}
    pmanifest=json.loads((PARTICLES/'manifest.json').read_text());pframes={f['part']:f for f in pmanifest['frames']}
    state=json.loads(CACHE.read_text()) if CACHE.exists() else dict(status='validating',started_utc=stamp(),frames={},particle_coverage={},native_fingerprints_before=raw_fingerprints())
    state['scope']='Independent read-only surface repair verification; no CFD inputs/checkpoints/viewer files changed.'
    state['method']=dict(surface_frames_expected=201,particle_frames_expected=20,one_frame_at_a_time=True,chunk_records=250000,
        bulk_coverage='Every fluid record scanned. A bulk column is a fixed 1m XY bin with >=100 fluid records and >=0.3m vertical extent; it must contain at least one reconstructed interface vertex.',
        coverage_limitation='Bulk-column coverage detects missing surface regions. It does not validate thin spray, sub-grid interfaces, topology of physical barrels, or CFD convergence.',
        edge_limit_m=math.sqrt(3)*.12+1e-4,seam='Independent undirected-index incidence for all mesh edges whose endpoints lie at x=0; incidence must equal2.',
        native_integrity='All201 native frame sizes/mtimes compared before/after validation; original particle derivative SHA256 checked for all20 exported frames. This is not an all-checkpoint cryptographic audit.')
    last_progress=None
    while True:
        manifest=json.loads((SURFACE/'manifest.json').read_text());frames=manifest['frames']
        if [f['part'] for f in frames]!=list(range(201)):raise ValueError('Surface sequence is not exactly0..200')
        for frame in frames:
            if not frame.get('available') or frame.get('conversion_pipeline')!=PIPELINE:continue
            key=str(frame['part']);cached=state['frames'].get(key)
            if not cached or cached.get('signature')!=signature(frame):
                state['frames'][key]=validate_frame(frame,orig[frame['part']])
                atomic(CACHE,state)
            if frame['part'] in pframes:
                cached=state['particle_coverage'].get(key)
                if not cached or cached.get('surface_signature')!=signature(frame):
                    state['particle_coverage'][key]=validate_particle_coverage(pframes[frame['part']],frame)
                    atomic(CACHE,state)
                    print(json.dumps({'coverage_part':frame['part'],'bulk_missing':state['particle_coverage'][key]['bulk_columns_without_surface']}),flush=True)
        progress=(len(state['frames']),len(state['particle_coverage']))
        state.update(updated_utc=stamp(),surface_frames_validated=progress[0],particle_frames_validated=progress[1])
        if progress!=last_progress:print(json.dumps({'validated_surfaces':progress[0],'validated_particle_fields':progress[1]}),flush=True);last_progress=progress
        sentinel=REPAIR/'metadata_finalized.json'
        if progress==(201,20) and sentinel.exists():
            final=json.loads((SURFACE/'manifest.json').read_text());frames=final['frames']
            if any(state['frames'][str(f['part'])]['signature']!=signature(f) for f in frames):continue
            for frame in frames:
                if not frame.get('vtk_exact_merged') or 'vtk_sha256' not in frame or 'native_command' in frame:
                    raise ValueError('Final native VTK/provenance cleanup incomplete')
                path=SURFACE/frame['vtk_file'];actual=sha(path)
                if actual!=frame['vtk_sha256']:raise ValueError('Repaired native VTK SHA256 mismatch')
                state['frames'][str(frame['part'])].update(vtk_file=frame['vtk_file'],vtk_bytes=path.stat().st_size,vtk_sha256=actual,vtk_exact_merge_recorded=True)
            after=raw_fingerprints()
            if after!=state['native_fingerprints_before']:raise ValueError('Native frame metadata changed during independent validation')
            case=Path(final['source_case_xml']);case_sha=sha(case)
            if case_sha!=original['source_case_xml_sha256'] or case_sha!=final['source_case_xml_sha256']:raise ValueError('Native case XML hash changed')
            extent_path=CACHE.parent/'particle_extent_validation.json'
            extents=json.loads(extent_path.read_text())
            if sorted(f['part'] for f in extents['frames'])!=sorted(pframes):raise ValueError('All-fluid extent audit incomplete')
            allpass=all(x['pass_validation'] for x in state['frames'].values()) and all(x['pass_validation'] for x in state['particle_coverage'].values()) and extents['status']=='passed'
            state.update(status='passed' if allpass else 'review_required',pass_validation=allpass,completed_utc=stamp(),
                surface_manifest_sha256=sha(SURFACE/'manifest.json'),original_surface_manifest_sha256=sha(REPAIR/'original_surface_manifest.json'),
                case_xml=str(case),case_xml_sha256=case_sha,native_frames_metadata_unchanged=True,native_frames_count=len(after),
                original_native_particle_count=35143586,original_native_fluid_count=26705290,
                repaired_pipeline=PIPELINE,repair_finalization=json.loads(sentinel.read_text()),
                all_fluid_extent_validation=extents,all_fluid_extent_report_sha256=sha(extent_path),
                maximum_triangle_edge_m=max(f['maximum_triangle_edge_m'] for f in state['frames'].values()),
                total_bulk_column_checks=sum(f['bulk_water_columns'] for f in state['particle_coverage'].values()),
                missing_bulk_columns=sum(f['bulk_columns_without_surface'] for f in state['particle_coverage'].values()))
            state['frames']=[state['frames'][str(i)] for i in range(201)]
            state['particle_coverage']=[state['particle_coverage'][str(i)] for i in sorted(pframes)]
            atomic(OUTPUT,state)
            print(json.dumps({'status':state['status'],'report':str(OUTPUT),'surfaces':201,'particle_frames':20,'missing_bulk_columns':state['missing_bulk_columns']}),flush=True)
            return 0 if allpass else 2
        state['status']='waiting_for_finalizer' if progress==(201,20) else 'validating'
        atomic(CACHE,state)
        if not args.watch or time.monotonic()-started>=args.max_seconds:return 0
        time.sleep(20)


if __name__=='__main__':
    raise SystemExit(main())
