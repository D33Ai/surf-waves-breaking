#!/usr/bin/env python3
"""Export all saved SPH records, without cropping or thinning, for browser review.

Native BI4 remains the authoritative full-precision source. Browser records use
float32 xyz/speed/density/kind (24 bytes); ID is not a float and is not exported.
The optional exact native dump preserves float64 xyz, uint32 IDs, float32 vel/rho.
Run this after a checkpoint is fully saved, independently from the GPU solver.
"""
from __future__ import annotations
import os
os.environ.setdefault('OMP_NUM_THREADS', '2')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
import argparse, csv, datetime, hashlib, json, shutil, subprocess, tempfile
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np


def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def atomic_json(path, payload):
    temp = path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(payload, indent=2, allow_nan=False)+'\n')
    os.replace(temp, path)


def number(value):
    return int(str(value).replace(',', ''))


def boundary_blocks(case_xml):
    if not case_xml:
        return []
    tree = ET.parse(case_xml)
    blocks = tree.find('execution/particles')
    if blocks is None:
        raise ValueError('Case XML has no execution/particles blocks')
    return [(int(b.get('begin')), int(b.get('begin'))+int(b.get('count')),
             {'fixed':1,'moving':2,'floating':3}[b.tag])
            for b in blocks if b.tag in ('fixed','moving','floating')]


def export_raw(raw, destination, blocks, chunk_size=200000):
    header = np.fromfile(raw, dtype='<u4', count=2)
    if len(header) != 2:
        raise ValueError('Incomplete native dump header')
    n, nb = map(int, header)
    if n < 1 or raw.stat().st_size != 8+n*44:
        raise ValueError('Native dump byte count does not match the 44-byte native field layout')
    xyz = np.memmap(raw, '<f8', mode='r', offset=8, shape=(n,3))
    ids = np.memmap(raw, '<u4', mode='r', offset=8+n*24, shape=(n,))
    vel = np.memmap(raw, '<f4', mode='r', offset=8+n*28, shape=(n,3))
    rho = np.memmap(raw, '<f4', mode='r', offset=8+n*40, shape=(n,))
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=destination.parent, prefix='.'+destination.name, suffix='.tmp')
    temp = Path(name)
    digest = hashlib.sha256()
    counts = np.zeros(5, dtype=np.int64)
    lower, upper = np.full(3,np.inf), np.full(3,-np.inf)
    speed_max, density_min, density_max, precision_error = 0., np.inf, -np.inf, 0.
    try:
        with os.fdopen(handle, 'wb') as output:
            for offset in range(0,n,chunk_size):
                stop = min(n,offset+chunk_size)
                p, ident, velocity, density = xyz[offset:stop], ids[offset:stop], vel[offset:stop], rho[offset:stop]
                if not np.isfinite(p).all() or not np.isfinite(velocity).all() or not np.isfinite(density).all():
                    raise ValueError('Nonfinite native data found; no records silently omitted')
                water = ident >= nb
                kind = np.where(water,0,4).astype(np.uint8)
                for low, high, value in blocks:
                    kind[(ident >= low)&(ident < high)&(~water)] = value
                counts += np.bincount(kind,minlength=5)
                records = np.empty((stop-offset,6), dtype='<f4')
                records[:,:3] = p
                records[:,3] = np.linalg.norm(velocity.astype(np.float64),axis=1)
                records[:,4] = density
                records[:,5] = kind
                if not np.isfinite(records).all():
                    raise ValueError('Native fields cannot be represented as finite browser float32')
                precision_error = max(precision_error,float(np.abs(records[:,:3].astype(np.float64)-p).max()))
                if water.any():
                    speed_max = max(speed_max,float(records[water,3].max()))
                    density_min = min(density_min,float(density[water].min()))
                    density_max = max(density_max,float(density[water].max()))
                lower = np.minimum(lower,p.min(axis=0)); upper = np.maximum(upper,p.max(axis=0))
                content = memoryview(records).cast('B')
                output.write(content); digest.update(content)
            output.flush(); os.fsync(output.fileno())
        if temp.stat().st_size != n*24 or int(counts.sum()) != n:
            raise IOError('Output count does not preserve every saved record')
        os.replace(temp,destination)
    finally:
        for mapping in (xyz,ids,vel,rho): mapping._mmap.close()
        if temp.exists(): temp.unlink()
    return dict(file=destination.name,available=True,point_count=n,fluid_particles=int(counts[0]),
                boundary_particles=int(counts[1:].sum()),fixed_particles=int(counts[1]),
                moving_particles=int(counts[2]),floating_particles=int(counts[3]),
                unclassified_boundary_particles=int(counts[4]),bytes=n*24,sha256=digest.hexdigest(),
                native_boundary_id_threshold=nb,maximum_water_speed_m_s=speed_max,
                water_density_min_kg_m3=None if not counts[0] else density_min,
                water_density_max_kg_m3=None if not counts[0] else density_max,
                maximum_xyz_float32_conversion_error_m=precision_error,
                nativebounds=dict(zip(('xmin','ymin','zmin','xmax','ymax','zmax'),map(float,[*lower,*upper]))),
                full_particles=True,display_modulus=1,nonfinite_records=0)


def saved_rows(run):
    with (run/'RunPARTs.csv').open() as handle:
        return [r for r in csv.DictReader(handle,delimiter=';') if r.get('Part','').isdigit()]


def select_rows(rows,parts,interval,start,end):
    # Saved adaptive-step checkpoints can overshoot their nominal times slightly.
    # Anchor cadence to ideal targets rather than accumulating each overshoot.
    # Explicit native indices are authoritative, even outside nominal time bounds.
    tolerance = 1e-3
    if parts != 'all':
        wanted = {int(x) for x in parts.split(',')}
        rows = [r for r in rows if int(r['Part']) in wanted]
        if {int(r['Part']) for r in rows} != wanted:
            raise ValueError('Requested native part is not present in saved checkpoints')
        return rows
    rows = [r for r in rows if start-tolerance <= float(r['TimeStep [s]']) <= end+tolerance]
    if interval > 0 and rows:
        selected, next_time = [], start
        for r in rows:
            t = float(r['TimeStep [s]'])
            if t+tolerance >= next_time:
                selected.append(r)
                while next_time <= t+tolerance: next_time += interval
        if selected[-1] != rows[-1]: selected.append(rows[-1])
        rows=selected
    return rows


def surface_review_scope(status, allow_stopped=False, parts='all'):
    complete = bool((status.get('solver_complete') or status.get('status') == 'completed')
                    and status.get('returncode') == 0)
    stopped = status.get('status') == 'stopped' and status.get('solver_running') is False
    if not complete and not (allow_stopped and stopped and parts != 'all'):
        raise RuntimeError('Surface export requires successful completion, or explicit selected-part stopped-run diagnostic review')
    return dict(native_solver_status=status.get('status'), native_solver_complete=complete,
                diagnostic_stopped_run=not complete,
                review_scope='Selected saved states from a stopped, incomplete run' if not complete else 'Saved states from completed native run')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',required=True,type=Path)
    parser.add_argument('--helper',required=True,type=Path)
    parser.add_argument('--case-xml',type=Path)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--dp',type=float,required=True)
    parser.add_argument('--parts',default='all')
    parser.add_argument('--interval',type=float,default=0,help='Saved-time selection only. 0 exports every saved frame.')
    parser.add_argument('--start',type=float,default=0)
    parser.add_argument('--end',type=float,default=float('inf'))
    parser.add_argument('--keep-exact-dumps',action='store_true',help='Additional full-precision native field dumps; native BI4 is always retained.')
    args=parser.parse_args()
    args.run=args.run.resolve(); args.output=args.output.resolve(); args.output.mkdir(parents=True,exist_ok=True)
    if hasattr(os,'nice'): os.nice(12)
    import fcntl
    with (args.output/'.export.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        rows=select_rows(saved_rows(args.run),args.parts,args.interval,args.start,args.end)
        if not rows: raise ValueError('No completed saved checkpoints available')
        blocks=boundary_blocks(args.case_xml)
        manifest_path=args.output/'manifest.json'
        old=json.loads(manifest_path.read_text()) if manifest_path.is_file() else {}
        if old and (old.get('run')!=str(args.run) or old.get('layout')!='xyz-speed-density-kind-f32-le'):
            raise ValueError('Existing catalog belongs to a different run or layout')
        previous={f['part']:f for f in old.get('frames',[])}
        manifest=dict(schema_version=2,title='wave_bending_with_tubing_waves · full native particle review',run=str(args.run),
                      status='exporting',dp_m=args.dp,layout='xyz-speed-density-kind-f32-le',bytes_per_point=24,
                      kind_codes={'0':'fluid','1':'fixed boundary','2':'moving boundary','3':'floating boundary','4':'unclassified boundary'},
                      full_particles=True,spatial_sampling='none',requested_frame_interval_s=args.interval,requested_parts=args.parts,
                      source_case_xml=str(args.case_xml) if args.case_xml else None,
                      source_case_xml_sha256=hashlib.sha256(args.case_xml.read_bytes()).hexdigest() if args.case_xml else None,
                      conversion='Native float64 xyz converted to float32 for display only. Float32 velocity becomes speed; density remains float32. Native BI4 retains IDs, vectors, and original precision.',
                      frame_order='Native saved record order; particle IDs are not array indices and records must not be interpolated between saved frames.',
                      created_utc=old.get('created_utc',stamp()),frames=list(previous.values()))
        status_path=args.run/'status.json'
        if status_path.exists():
            source_status=json.loads(status_path.read_text())
            manifest.update(native_solver_status=source_status.get('status'),native_solver_complete=source_status.get('solver_complete') is True,
                            diagnostic_stopped_run=source_status.get('status')=='stopped' and source_status.get('solver_complete') is not True)
        wanted={int(r['Part']):r for r in rows}
        for part,row in wanted.items():
            if part not in previous:
                manifest['frames'].append(dict(part=part,time_s=float(row['TimeStep [s]']),available=False))
        manifest['frames'].sort(key=lambda f:f['part'])
        def publish():
            manifest['available_frames']=sum(bool(f.get('available')) for f in manifest['frames'])
            manifest['expected_frame_count']=len(manifest['frames'])
            manifest['updated_utc']=stamp()
            atomic_json(manifest_path,manifest)
        publish()
        try:
            with tempfile.TemporaryDirectory(prefix='.native-dump-',dir=args.output) as directory:
                raw=Path(directory)/'frame.raw'
                for frame in manifest['frames']:
                    part=frame['part']
                    if part not in wanted: continue
                    destination=args.output/f'frame_{part:04d}.bin'
                    if frame.get('available') and destination.is_file() and destination.stat().st_size==frame.get('bytes'):
                        continue
                    row=wanted[part]
                    required=number(row['NpSave'])*68+512*1024**2
                    actual_free=min(shutil.disk_usage(args.output).free,shutil.disk_usage('/mnt/c').free) if Path('/mnt/c').is_dir() else shutil.disk_usage(args.output).free
                    if actual_free<required:
                        raise RuntimeError('Insufficient disk headroom for the next full frame and temporary native dump')
                    source=args.run/'data'/f'Part_{part:04d}.bi4'
                    before=source.stat()
                    subprocess.run([str(args.helper),'dump',str(source),str(raw)],check=True,stdout=subprocess.DEVNULL)
                    after=source.stat()
                    if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
                        raise RuntimeError('Native checkpoint changed during extraction; retry after save completes')
                    metadata=export_raw(raw,destination,blocks)
                    if metadata['point_count'] != number(row['NpSave']):
                        raise ValueError('Full exported particle count disagrees with native RunPARTs NpSave')
                    if args.keep_exact_dumps:
                        exact=args.output/f'frame_{part:04d}.native.raw'
                        os.replace(raw,exact)
                        metadata['exact_native_dump']=exact.name
                        metadata['exact_native_dump_bytes']=exact.stat().st_size
                    else: raw.unlink()
                    frame.update(metadata); manifest['exporting_part']=part; publish()
                    print(f"wave_bending_with_tubing_waves full frame {part}: {metadata['point_count']:,} records at {frame['time_s']:g}s",flush=True)
            manifest['status']='ready'; manifest.pop('exporting_part',None); publish()
        except Exception as error:
            manifest.update(status='failed',error=f'{type(error).__name__}: {error}'); publish(); raise


if __name__=='__main__': main()
